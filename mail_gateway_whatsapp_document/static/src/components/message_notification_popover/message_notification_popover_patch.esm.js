/* R57: a "Retry" button on failed WhatsApp messages in the notification popover. */
import {MessageNotificationPopover} from "@mail/core/common/message_notification_popover";
import {Notification} from "@mail/core/common/notification_model";
import {fields} from "@mail/core/common/record";
import {patch} from "@web/core/utils/patch";
import {useService} from "@web/core/utils/hooks";

patch(Notification.prototype, {
    setup() {
        super.setup(...arguments);
        this.whatsapp_can_retry = fields.Attr(false);
    },
});

patch(MessageNotificationPopover.prototype, {
    setup() {
        super.setup(...arguments);
        this.orm = useService("orm");
    },
    async onClickWhatsappRetry(notification) {
        await this.orm.call("mail.notification", "action_whatsapp_retry", [
            [notification.id],
        ]);
        this.props.close?.();
    },
});
