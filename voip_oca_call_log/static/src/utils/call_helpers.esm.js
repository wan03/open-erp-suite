/*
    Copyright 2026 open-erp-suite contributors
    License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
*/

/**
 * Start a call from what the widget shows (R6, R7): an activity links the
 * call to the activity's record and to the activity; a recent call to the
 * record of that call; a contact to the contact.
 *
 * @param {Object} agent the voip_agent_oca service
 * @param {Object} selection {partner, activity, call, number}
 */
export function callFromWidget(agent, {partner, activity, call, number}) {
    if (activity && activity.id) {
        return agent.call({
            number,
            partner,
            record: {model: activity.res_model, id: activity.res_id},
            activityId: activity.id,
        });
    }
    if (call && call.id) {
        const callPartner = call.partner && call.partner.id ? call.partner : partner;
        return agent.call({
            number: number || call.phoneNumber,
            partner: callPartner,
            record: call.linkedRecord || false,
        });
    }
    return agent.call({
        number,
        partner,
        record: partner && partner.id ? {model: "res.partner", id: partner.id} : false,
    });
}

/**
 * Reload the chatter of the call's linked record if it is shown, so that the
 * call note (R17, R19) appears without reloading the page.
 *
 * @param {Object} store the mail store
 * @param {Object} call a voip.call record of the store
 */
export function refreshLinkedThread(store, call) {
    const record = call && call.linkedRecord;
    if (!record || !store.Thread) {
        return;
    }
    const thread = store.Thread.get({model: record.model, id: record.id});
    if (thread) {
        thread.fetchNewMessages();
    }
}
