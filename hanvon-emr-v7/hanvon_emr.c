// SPDX-License-Identifier: GPL-2.0
#include <linux/module.h>
#include <linux/delay.h>
#include <linux/gpio/consumer.h>
#include <linux/slab.h>
#include <linux/input.h>
#include <linux/of.h>
#include <linux/platform_device.h>
#include <linux/tty.h>
#include <linux/tty_driver.h>
#include <linux/tty_flip.h>

#include <linux/mutex.h>
#include <linux/workqueue.h>
#include <linux/jiffies.h>
#include <linux/interrupt.h>
#include <linux/pm_wakeup.h>

/* Exported by the Hanvon fork's drivers/input/input.c. */
extern volatile int pen_than_touch;
#define HANVON_SIDE_KEY 0x152

struct hanvon {
	int dx, dy, irq;
	bool armed;
	bool detached;
	struct mutex owner;
	struct tty_struct *tty;
	struct device *tty_dev;
	struct device_attribute release_attr, reclaim_attr;
	const struct tty_port_client_operations *saved_ops;
	void *saved_data;
	bool enabled, debug, switched, updating, reset_high;
	u8 finger;
	struct gpio_desc *update;
	struct delayed_work timeout;
	unsigned long deadline;
	struct class controls;
	u8 active;
	struct input_dev *input;
	struct gpio_desc *power, *reset;
	struct mutex lock;
	bool suspended;
	u8 data[7];
	unsigned int used;
};

static void release_tool(struct hanvon *pen)
{
	pen->active = 0;
	input_report_key(pen->input, BTN_TOOL_FINGER, 0);
	input_report_key(pen->input, KEY_SHOP, 0);
	WRITE_ONCE(pen_than_touch, 0);
	input_report_key(pen->input, BTN_TOUCH, 0);
	input_report_key(pen->input, BTN_TOOL_PEN, 0);
	input_report_key(pen->input, BTN_TOOL_RUBBER, 0);
	input_report_key(pen->input, HANVON_SIDE_KEY, 0);
	input_report_abs(pen->input, ABS_PRESSURE, 0);
	input_sync(pen->input);
}

/* Recover if UART loses the final release frame. */
static void pen_timeout(struct work_struct *work)
{
	struct hanvon *pen = container_of(to_delayed_work(work),
					  struct hanvon, timeout);

	mutex_lock(&pen->lock);
	if (pen->active && time_after_eq(jiffies, pen->deadline)) {
		pen->used = 0;
		release_tool(pen);
	}
	mutex_unlock(&pen->lock);
}

static void report_frame(struct hanvon *pen)
{
	struct input_dev *input = pen->input;
	const u8 *b = pen->data;
	unsigned int x = (b[1] << 9) | (b[2] << 2) | (b[6] >> 5);
	unsigned int y = (b[3] << 9) | (b[4] << 2) | ((b[6] >> 3) & 3);
	unsigned int pressure = b[5] | ((b[6] & 7) << 7);
	bool contact = b[0] == 0xa1 || b[0] == 0xa3 || b[0] == 0xa5;

	if ((b[0] < 0xa0 || b[0] > 0xa5) && b[0] != 0xe0)
		return;
	if (contact && (x > 10206 || y > 7422))
		return;

	/* As in wacom_w8001, finish the previous tool's frame first. */
	if (contact && pen->active && pen->active != b[0])
		release_tool(pen);
	pen->active = contact ? b[0] : 0;
	if (contact) {
		unsigned long delay = msecs_to_jiffies(500);

		pen->deadline = jiffies + delay;
		mod_delayed_work(system_wq, &pen->timeout, delay);
	}
	WRITE_ONCE(pen_than_touch, contact);
	input_report_key(input, BTN_TOUCH, contact);
	input_report_key(input, BTN_TOOL_PEN, b[0] == 0xa1);
	input_report_key(input, BTN_TOOL_RUBBER, b[0] == 0xa5);
	input_report_key(input, BTN_TOOL_FINGER, b[0] == 0xa3 && pen->finger);
	input_report_key(input, KEY_SHOP, b[0] == 0xa3 && !pen->finger);
	input_report_key(input, HANVON_SIDE_KEY, b[0] == 0xa3 && !pen->finger);
	if (pen->debug)
		pr_info_ratelimited("hanvon: status=%02x pressure=%u\n", b[0], pressure);
	if (x <= 10206 && y <= 7422) {
		input_report_abs(input, ABS_X, clamp((int)(x * 1871 / 10206) + pen->dx, 0, 1871));
		input_report_abs(input, ABS_Y, clamp(1404 - (int)(y * 1403 / 7422) + pen->dy, 0, 1403));
	}
	input_report_abs(input, ABS_PRESSURE, contact ? pressure : 0);
	input_sync(input);
}

static int receive(struct tty_port *port, const u8 *bytes,
		   const unsigned char *flags, size_t count)
{
	struct hanvon *pen = port->client_data;
	size_t i;

	mutex_lock(&pen->lock);
	if (pen->detached || pen->suspended || !pen->enabled || pen->updating || !pen->reset_high)
		goto done;
	for (i = 0; i < count; i++) {
		if (flags && flags[i] != TTY_NORMAL) {
			pen->used = 0;
			continue;
		}
		if (bytes[i] & 0x80)
			pen->used = 0;
		else if (!pen->used)
			continue;
		pen->data[pen->used++] = bytes[i];
		if (pen->used == sizeof(pen->data)) {
			pen->used = 0;
			report_frame(pen);
		}
	}
done:
	mutex_unlock(&pen->lock);
	return count;
}

static void tx_ready(struct tty_port *port)
{
	/* This client only receives bytes. */
}

static const struct tty_port_client_operations ops = {
	.receive_buf = receive,
	.write_wakeup = tx_ready,
};

static void configure_uart(struct tty_struct *tty)
{
	struct ktermios mode = tty->termios;

	mode.c_iflag = 0;
	mode.c_lflag = 0;
	mode.c_oflag = 0;
	mode.c_cflag &= ~(CSIZE | PARENB | CSTOPB | CRTSCTS | CBAUD);
	mode.c_cflag |= CS8 | CLOCAL | CREAD;
	tty_termios_encode_baud_rate(&mode, 57600, 57600);
	tty_set_termios(tty, &mode);
}

/* Caller serializes ownership. Never wait for the TTY buffer under pen->lock. */
static int claim_uart(struct hanvon *pen)
{
	struct tty_struct *tty;
	struct tty_port *port;
	dev_t number;
	int err;

	if (pen->tty)
		return 0;
	err = tty_dev_name_to_number("ttyS5", &number);
	if (err)
		return -EPROBE_DEFER;
	tty = tty_kopen(number);
	if (IS_ERR(tty))
		return PTR_ERR(tty);
	port = tty->port;
	if (!tty->ops->open || !tty->ops->close ||
	    !tty->dev || !tty->dev->parent ||
	    !of_device_is_compatible(tty->dev->parent->of_node, "snps,dw-apb-uart") ||
	    !of_property_read_bool(tty->dev->parent->of_node, "uart_penport") ||
	    (pen->tty_dev && tty->dev != pen->tty_dev)) {
		err = -ENODEV;
		goto fail;
	}
	err = tty->ops->open(tty, NULL);
	if (err) {
		tty->ops->close(tty, NULL);
		goto fail;
	}
	tty_unlock(tty);
	configure_uart(tty);
	tty_buffer_lock_exclusive(port);
	pen->saved_ops = port->client_ops;
	pen->saved_data = port->client_data;
	port->client_data = pen;
	port->client_ops = &ops;
	tty_buffer_unlock_exclusive(port);
	pen->tty = tty;
	mutex_lock(&pen->lock);
	pen->detached = false;
	mutex_unlock(&pen->lock);
	return 0;
fail:
	tty_unlock(tty);
	tty_kclose(tty);
	return err;
}

static void drop_uart(struct hanvon *pen)
{
	struct tty_struct *tty = pen->tty;
	struct tty_port *port;

	if (!tty)
		return;
	port = tty->port;
	mutex_lock(&pen->lock);
	pen->detached = true;
	pen->used = 0;
	release_tool(pen);
	mutex_unlock(&pen->lock);
	tty_lock(tty);
	tty->ops->close(tty, NULL);
	tty_unlock(tty);
	tty_buffer_lock_exclusive(port);
	port->client_ops = pen->saved_ops;
	port->client_data = pen->saved_data;
	tty_buffer_unlock_exclusive(port);
	tty_kclose(tty);
	pen->tty = NULL;
}

static ssize_t release_show(struct device *dev, struct device_attribute *attr,
			    char *buf)
{
	return 0;
}

static ssize_t release_store(struct device *dev, struct device_attribute *attr,
			     const char *buf, size_t count)
{
	struct hanvon *pen = container_of(attr, struct hanvon, release_attr);

	if (sysfs_streq(buf, "0"))
		return count;
	if (!sysfs_streq(buf, "1"))
		return -EINVAL;
	mutex_lock(&pen->owner);
	if (pen->suspended) {
		mutex_unlock(&pen->owner);
		return -EBUSY;
	}
	drop_uart(pen);
	mutex_unlock(&pen->owner);
	return count;
}

static ssize_t reclaim_store(struct device *dev, struct device_attribute *attr,
			     const char *buf, size_t count)
{
	struct hanvon *pen = container_of(attr, struct hanvon, reclaim_attr);
	int err;

	if (!sysfs_streq(buf, "1"))
		return -EINVAL;
	mutex_lock(&pen->owner);
	if (pen->suspended || pen->updating || !pen->reset_high)
		err = -EBUSY;
	else
		err = claim_uart(pen);
	mutex_unlock(&pen->owner);
	if (err)
		return err;
	return count;
}

static void unregister_uart(void *data)
{
	struct hanvon *pen = data;

	device_remove_file(pen->tty_dev, &pen->reclaim_attr);
	device_remove_file(pen->tty_dev, &pen->release_attr);
	drop_uart(pen);
	put_device(pen->tty_dev);
}

static int register_uart(struct device *dev, struct hanvon *pen)
{
	int err = claim_uart(pen);

	if (err)
		return err;
	pen->tty_dev = get_device(pen->tty->dev);
	sysfs_attr_init(&pen->release_attr.attr);
	pen->release_attr.attr.name = "port_release";
	pen->release_attr.attr.mode = 0600;
	pen->release_attr.show = release_show;
	pen->release_attr.store = release_store;
	sysfs_attr_init(&pen->reclaim_attr.attr);
	pen->reclaim_attr.attr.name = "port_reclaim";
	pen->reclaim_attr.attr.mode = 0200;
	pen->reclaim_attr.store = reclaim_store;
	err = device_create_file(pen->tty_dev, &pen->release_attr);
	if (err)
		goto fail;
	err = device_create_file(pen->tty_dev, &pen->reclaim_attr);
	if (err) {
		device_remove_file(pen->tty_dev, &pen->release_attr);
		goto fail;
	}
	return devm_add_action_or_reset(dev, unregister_uart, pen);
fail:
	drop_uart(pen);
	put_device(pen->tty_dev);
	return err;
}

static void power_off(void *data)
{
	struct hanvon *pen = data;

	gpiod_set_raw_value_cansleep(pen->update, 0);
	gpiod_set_value_cansleep(pen->power, 0);
	gpiod_set_value_cansleep(pen->reset, 0);
}

static void power_on(struct hanvon *pen)
{
	gpiod_set_value_cansleep(pen->power, 1);
	gpiod_set_value_cansleep(pen->reset, 1);
	msleep(10);
	gpiod_set_value_cansleep(pen->reset, 0);
	msleep(10);
	gpiod_set_value_cansleep(pen->reset, 1);
}

static ssize_t xy_calibration_show(struct class *cls,
		struct class_attribute *attr, char *buf)
{
	struct hanvon *pen = container_of(cls, struct hanvon, controls);
	int len;

	mutex_lock(&pen->lock);
	len = scnprintf(buf, PAGE_SIZE, "%d,%d", pen->dx, pen->dy);
	mutex_unlock(&pen->lock);
	return len;
}

static ssize_t xy_calibration_store(struct class *cls,
		struct class_attribute *attr, const char *buf, size_t count)
{
	struct hanvon *pen = container_of(cls, struct hanvon, controls);
	char text[32], *right = text, *left;
	int x, y;

	if (!count || count >= sizeof(text))
		return -EINVAL;
	memcpy(text, buf, count);
	text[count] = 0;
	left = strsep(&right, ",");
	if (!right || kstrtoint(left, 10, &x) || kstrtoint(right, 10, &y))
		return -EINVAL;
	if (x < -1871 || x > 1871 || y < -1403 || y > 1403)
		return -ERANGE;
	mutex_lock(&pen->lock);
	pen->dx = x;
	pen->dy = y;
	mutex_unlock(&pen->lock);
	return count;
}
static CLASS_ATTR_RW(xy_calibration);

static ssize_t control_show(struct class *cls, struct class_attribute *attr,
			    char *buf)
{
	struct hanvon *pen = container_of(cls, struct hanvon, controls);
	const char *name = attr->attr.name;
	int n;

	mutex_lock(&pen->lock);
	if (!strcmp(name, "pentofinger"))
		n = scnprintf(buf, PAGE_SIZE, "%u,0,0\n", pen->finger);
	else if (!strcmp(name, "pen_switch"))
		n = scnprintf(buf, PAGE_SIZE, "%u\n", pen->switched);
	else if (!strcmp(name, "pen_onoff"))
		n = scnprintf(buf, PAGE_SIZE, "%u\n", pen->enabled);
	else if (!strcmp(name, "tablet_debug"))
		n = scnprintf(buf, PAGE_SIZE, "%u\n", pen->debug);
	else if (!strcmp(name, "emr_reset"))
		n = scnprintf(buf, PAGE_SIZE, "%u\n", pen->reset_high);
	else
		n = scnprintf(buf, PAGE_SIZE, "%u\n", pen->updating);
	mutex_unlock(&pen->lock);
	return n;
}

static ssize_t control_store(struct class *cls, struct class_attribute *attr,
			     const char *buf, size_t count)
{
	struct hanvon *pen = container_of(cls, struct hanvon, controls);
	const char *name = attr->attr.name;
	const char *value = buf;
	u8 flag;

	if (!strcmp(name, "pentofinger")) {
		if (count < 3 || strncmp(buf, "1,", 2))
			return -EINVAL;
		value += 2;
	}
	if (kstrtou8(value, 10, &flag) || flag > 1)
		return -EINVAL;
	mutex_lock(&pen->owner);
	mutex_lock(&pen->lock);
	if (pen->suspended) {
		mutex_unlock(&pen->lock);
		mutex_unlock(&pen->owner);
		return -EBUSY;
	}
	if (!strcmp(name, "tablet_debug")) {
		pen->debug = flag;
	} else if (!strcmp(name, "pen_switch")) {
		pen->switched = flag;
	} else {
		pen->used = 0;
		release_tool(pen);
		if (!strcmp(name, "pentofinger"))
			pen->finger = flag;
		else if (!strcmp(name, "pen_onoff"))
			pen->enabled = flag;
		else if (!strcmp(name, "emr_reset")) {
			gpiod_set_value_cansleep(pen->reset, flag);
			pen->reset_high = flag;
		} else {
			gpiod_set_raw_value_cansleep(pen->update, flag);
			pen->updating = flag;
		}
	}
	mutex_unlock(&pen->lock);
	mutex_unlock(&pen->owner);
	return count;
}

static struct class_attribute controls[] = {
	__ATTR(pen_switch, 0644, control_show, control_store),
	__ATTR(pen_onoff, 0644, control_show, control_store),
	__ATTR(pentofinger, 0644, control_show, control_store),
	__ATTR(tablet_debug, 0644, control_show, control_store),
	__ATTR(emr_reset, 0600, control_show, control_store),
	__ATTR(emr_update, 0600, control_show, control_store),
};

static void unregister_controls(void *data)
{
	struct hanvon *pen = data;
	unsigned int i;

	for (i = 0; i < ARRAY_SIZE(controls); i++)
		class_remove_file(&pen->controls, &controls[i]);
	class_remove_file(&pen->controls, &class_attr_xy_calibration);
	class_unregister(&pen->controls);
}

static irqreturn_t pen_irq(int irq, void *data)
{
	struct device *dev = data;

	pm_wakeup_event(dev, 0);
	return IRQ_HANDLED;
}

static void disable_wakeup(void *data)
{
	struct device *dev = data;
	struct hanvon *pen = dev_get_drvdata(dev);

	if (pen->armed) {
		disable_irq(pen->irq);
		disable_irq_wake(pen->irq);
	}
	device_init_wakeup(dev, false);
}

static int setup_wakeup(struct device *dev, struct hanvon *pen)
{
	struct gpio_desc *line;
	int err;

	line = devm_gpiod_get_optional(dev, "wake", GPIOD_IN);
	if (IS_ERR(line))
		return PTR_ERR(line);
	if (!line)
		return 0;
	pen->irq = gpiod_to_irq(line);
	if (pen->irq < 0)
		return pen->irq;
	err = devm_request_irq(dev, pen->irq, pen_irq,
			IRQF_TRIGGER_RISING | IRQF_TRIGGER_FALLING, "emr_int", dev);
	if (err)
		return err;
	disable_irq(pen->irq);
	err = device_init_wakeup(dev, true);
	if (err)
		return err;
	return devm_add_action_or_reset(dev, disable_wakeup, dev);
}

static int hanvon_suspend(struct device *dev)
{
	struct hanvon *pen = dev_get_drvdata(dev);

	mutex_lock(&pen->owner);
	mutex_lock(&pen->lock);
	if (pen->detached) {
		pen->suspended = true;
		mutex_unlock(&pen->lock);
		mutex_unlock(&pen->owner);
		return 0;
	}
	if (pen->updating || !pen->reset_high) {
		mutex_unlock(&pen->lock);
		mutex_unlock(&pen->owner);
		return -EBUSY;
	}
	pen->suspended = true;
	pen->used = 0;
	release_tool(pen);
	mutex_unlock(&pen->lock);
	if (pen->irq > 0 && device_may_wakeup(dev) &&
	    !enable_irq_wake(pen->irq)) {
		pen->armed = true;
		enable_irq(pen->irq);
	} else {
		power_off(pen);
	}
	mutex_unlock(&pen->owner);
	return 0;
}

static int hanvon_resume(struct device *dev)
{
	struct hanvon *pen = dev_get_drvdata(dev);


	bool retained = pen->armed;

	mutex_lock(&pen->owner);
	if (retained) {
		disable_irq(pen->irq);
		disable_irq_wake(pen->irq);
		pen->armed = false;
	}
	if (pen->tty)
		configure_uart(pen->tty);
	if (!retained && !pen->detached)
		power_on(pen);
	mutex_lock(&pen->lock);
	pen->suspended = false;
	mutex_unlock(&pen->lock);
	mutex_unlock(&pen->owner);
	return 0;
}

static SIMPLE_DEV_PM_OPS(hanvon_pm, hanvon_suspend, hanvon_resume);

static void stop_input(void *data)
{
	struct hanvon *pen = data;

	mutex_lock(&pen->lock);
	pen->suspended = true;
	pen->used = 0;
	release_tool(pen);
	mutex_unlock(&pen->lock);
	cancel_delayed_work_sync(&pen->timeout);
}

static int hanvon_probe(struct platform_device *dev)
{
	struct hanvon *pen;
	struct input_dev *input;
	unsigned int i;
	int err;

	pen = devm_kzalloc(&dev->dev, sizeof(*pen), GFP_KERNEL);
	if (!pen)
		return -ENOMEM;
	mutex_init(&pen->lock);
	mutex_init(&pen->owner);
	INIT_DELAYED_WORK(&pen->timeout, pen_timeout);
	pen->suspended = true;
	pen->enabled = true;
	pen->reset_high = true;
	/* Stock emr_update uses raw low with an active-low DT flag. */
	pen->update = devm_gpiod_get(&dev->dev, "update", GPIOD_ASIS);
	if (IS_ERR(pen->update))
		return PTR_ERR(pen->update);
	err = gpiod_direction_output_raw(pen->update, 0);
	if (err)
		return err;
	pen->power = devm_gpiod_get(&dev->dev, "power", GPIOD_OUT_LOW);
	if (IS_ERR(pen->power))
		return PTR_ERR(pen->power);
	pen->reset = devm_gpiod_get(&dev->dev, "reset", GPIOD_OUT_LOW);
	if (IS_ERR(pen->reset))
		return PTR_ERR(pen->reset);
	err = devm_add_action_or_reset(&dev->dev, power_off, pen);
	if (err)
		return err;
	input = devm_input_allocate_device(&dev->dev);
	if (!input)
		return -ENOMEM;
	pen->input = input;
	input->name = "pen_touch";
	input->id.bustype = BUS_RS232;
	__set_bit(INPUT_PROP_DIRECT, input->propbit);
	input_set_capability(input, EV_KEY, BTN_TOUCH);
	input_set_capability(input, EV_KEY, BTN_TOOL_PEN);
	input_set_capability(input, EV_KEY, BTN_TOOL_RUBBER);
	input_set_capability(input, EV_KEY, HANVON_SIDE_KEY);
	input_set_capability(input, EV_KEY, BTN_TOOL_FINGER);
	input_set_capability(input, EV_KEY, KEY_SHOP);
	input_set_abs_params(input, ABS_X, 0, 1872, 0, 0);
	input_set_abs_params(input, ABS_Y, 0, 1404, 0, 0);
	input_set_abs_params(input, ABS_PRESSURE, 0, 1024, 0, 0);
	err = input_register_device(input);
	if (err)
		return err;
	platform_set_drvdata(dev, pen);
	err = register_uart(&dev->dev, pen);
	if (err)
		return err;
	err = devm_add_action_or_reset(&dev->dev, stop_input, pen);
	if (err)
		return err;
	err = setup_wakeup(&dev->dev, pen);
	if (err)
		return err;
	err = hanvon_resume(&dev->dev);
	if (err)
		return err;
	pen->controls.name = "pen_switch";
	pen->controls.owner = THIS_MODULE;
	err = class_register(&pen->controls);
	if (err)
		return err;
	err = class_create_file(&pen->controls, &class_attr_xy_calibration);
	if (err) {
		class_unregister(&pen->controls);
		return err;
	}
	for (i = 0; i < ARRAY_SIZE(controls); i++) {
		err = class_create_file(&pen->controls, &controls[i]);
		if (err) {
			while (i)
				class_remove_file(&pen->controls, &controls[--i]);
			class_remove_file(&pen->controls, &class_attr_xy_calibration);
			class_unregister(&pen->controls);
			return err;
		}
	}
	return devm_add_action_or_reset(&dev->dev, unregister_controls, pen);
}

static const struct of_device_id ids[] = {
	{ .compatible = "hanvon,n10touch-2024-emr" },
	{}
};
MODULE_DEVICE_TABLE(of, ids);

static struct platform_driver hanvon_driver = {
	.driver = { .name = "hanvon-emr", .of_match_table = ids, .pm = &hanvon_pm },
	.probe = hanvon_probe,
};
module_platform_driver(hanvon_driver);
MODULE_LICENSE("GPL");
