#include <assert.h>
#include <stdbool.h>
#include <stddef.h>
typedef unsigned char u8;
struct input_dev { int v[512]; int sync; };
struct tty_port { void *client_data; };
struct device_attribute { int n; };
#define TTY_NORMAL 0

#define input_report_key(d,k,x) ((d)->v[k]=(x))
#define input_report_abs input_report_key
#define input_sync(d) ((d)->sync++)
#define BTN_TOUCH 330
#define BTN_TOOL_PEN 320
#define BTN_TOOL_RUBBER 321
#define ABS_X 0
#define ABS_Y 1
#define ABS_PRESSURE 24
#define min(a,b) ((a)<(b)?(a):(b))
struct mutex { int held; };
#define mutex_lock(m) assert(!(m)->held++)
#define mutex_unlock(m) assert((m)->held-- == 1)
volatile int pen_than_touch;
#define WRITE_ONCE(a,b) ((a)=(b))
#define HANVON_SIDE_KEY 0x152

struct class { int dummy; };
#define clamp(v,l,h) ((v)<(l)?(l):((v)>(h)?(h):(v)))
#define BTN_TOOL_FINGER 325
#define KEY_SHOP 221
#define pr_info_ratelimited(...) ((void)0)
struct work_struct { int dummy; };
struct delayed_work { struct work_struct work; };

#define to_delayed_work(w) ((struct delayed_work *)(w))
#define container_of(p,t,m) ((t *)((char *)(p)-offsetof(t,m)))
#define time_after_eq(a,b) ((long)((a)-(b))>=0)
#define msecs_to_jiffies(ms) (ms)
#define mod_delayed_work(q,w,d) ((void)0)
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


#include <errno.h>
#include <string.h>
#define sysfs_streq(a,b) (!strcmp(a,b))
static int busy, closes;
static void drop_uart(struct hanvon *pen)
{
 if (!pen->detached) closes++;
 pen->detached=true;
}
static int claim_uart(struct hanvon *pen)
{
 if (busy) return -EBUSY;
 pen->detached=false;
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


int main(void)
{
 struct hanvon p={.reset_high=true};
 assert(release_store(NULL,&p.release_attr,"0",1)==1 && !p.detached);
 assert(release_store(NULL,&p.release_attr,"1",1)==1 && p.detached);
 assert(release_store(NULL,&p.release_attr,"1",1)==1 && closes==1);
 busy=1;
 assert(reclaim_store(NULL,&p.reclaim_attr,"1",1)==-EBUSY && p.detached);
 busy=0;
 p.updating=true;
 assert(reclaim_store(NULL,&p.reclaim_attr,"1",1)==-EBUSY);
 p.updating=false;
 assert(reclaim_store(NULL,&p.reclaim_attr,"1",1)==1 && !p.detached);
 assert(!p.owner.held);
 return 0;
}
