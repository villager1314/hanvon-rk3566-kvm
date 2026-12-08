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
static unsigned long jiffies;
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

int main(void){
 struct input_dev in={0};
 struct hanvon pen={.input=&in,.enabled=true,.reset_high=true};
 struct tty_port dev={&pen};
 u8 frame[]={1,160,1,161,19,119,14,63,127,87};
 receive(&dev,frame,NULL,5);
 assert(!in.sync);
 receive(&dev,frame+5,NULL,5);
 assert(in.sync==1 && in.v[0]==1871 && in.v[1]==1 && in.v[24]==1023 && in.v[320]);
 for(int i=160;i<=165;i++){
  frame[3]=i;
  receive(&dev,frame+3,NULL,7);
  assert(in.v[221]==(i==163));
  assert(in.v[330]==(i&1) && in.v[321]==(i==165) && in.v[338]==(i==163));
 }
 pen.dx=-10; pen.dy=20;
 receive(&dev,frame+3,NULL,7);
 assert(in.v[0]==1861 && in.v[1]==21);
 int before=in.sync;
 frame[3]=0xa1;
 receive(&dev,frame+3,NULL,7);
 assert(in.sync==before+2 && pen_than_touch && !in.v[321]);
 frame[3]=0xe0;
 receive(&dev,frame+3,NULL,7);
 assert(!pen_than_touch && !in.v[330] && !in.v[24]);
 before=in.sync;
 frame[3]=0xaf;
 receive(&dev,frame+3,NULL,7);
 assert(in.sync==before);
 pen.finger=1;
 frame[3]=0xa3;
 receive(&dev,frame+3,NULL,7);
 assert(in.v[325] && !in.v[338]);
 release_tool(&pen);
 assert(!in.v[325]);
 before=in.sync;
 frame[3]=0xa1;
 receive(&dev,frame+3,NULL,7);
 jiffies=400;
 receive(&dev,frame+3,NULL,7);
 jiffies=500;
 pen_timeout(&pen.timeout.work);
 assert(pen_than_touch);
 jiffies=900;
 pen_timeout(&pen.timeout.work);
 assert(!pen_than_touch && !in.v[330] && !in.v[24]);
 before=in.sync;
 pen.suspended=true;
 frame[3]=0xa1;
 receive(&dev,frame+3,NULL,7);
 assert(in.sync==before && !pen.used && !pen.lock.held);
 pen.suspended=false;
 pen.detached=true;
 receive(&dev,frame+3,NULL,7);
 assert(in.sync==before);
 pen.detached=false;
 unsigned char errors[]={0,0,1,0,0,0,0};
 receive(&dev,frame+3,errors,7);
 assert(in.sync==before);
 receive(&dev,frame+3,NULL,7);
 assert(in.sync==before+1);
 return 0;
}
