// SPDX-License-Identifier: GPL-2.0
/*
 * Copyright (c) 2020 Rockchip Electronics Co. Ltd.
 *
 * Author: Zorro Liu <zorro.liu@rock-chips.com>
 */

#include <linux/device.h>
#include <linux/err.h>
#include <linux/htfy_dbg.h>
#include <linux/init.h>
#include <linux/kernel.h>
#include <linux/module.h>
#include <linux/uaccess.h>
#include "ebc_dev.h"

static BLOCKING_NOTIFIER_HEAD(ebc_notifier_list);

int ebc_register_notifier(struct notifier_block *nb)
{
	int ret = 0;
	ret = blocking_notifier_chain_register(&ebc_notifier_list, nb);

	return ret;
}
EXPORT_SYMBOL(ebc_register_notifier);

int ebc_unregister_notifier(struct notifier_block *nb)
{
	return blocking_notifier_chain_unregister(&ebc_notifier_list, nb);
}
EXPORT_SYMBOL(ebc_unregister_notifier);

#if !IS_ENABLED(CONFIG_HTFY_EBC)
/* Vendor drivers use the HTFY names for the same EBC screen events. */
int htfy_ebc_register_notifier(struct notifier_block *nb)
{
	return ebc_register_notifier(nb);
}
EXPORT_SYMBOL(htfy_ebc_register_notifier);

int htfy_ebc_unregister_notifier(struct notifier_block *nb)
{
	return ebc_unregister_notifier(nb);
}
EXPORT_SYMBOL(htfy_ebc_unregister_notifier);
#endif

int ebc_notify(unsigned long event)
{
	return blocking_notifier_call_chain(&ebc_notifier_list, event, NULL);
}
