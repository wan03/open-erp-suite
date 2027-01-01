/**
 * One question of the worksheet on the phone (spec R52-R54): two large
 * buttons for yes/no, a number field with the numeric keyboard, a text area
 * with its counter, large options, photos with the company's notice.
 */

import {Component, useState} from "@odoo/owl";
import {_t} from "@web/core/l10n/translation";
import {sprintf} from "@web/core/utils/strings";

import {answerValue, linePhotos} from "../model.esm";

export class WorksheetLine extends Component {
    static template = "fieldservice_worker_day.WorksheetLine";
    static props = ["controller", "order", "line", "readonly", "revision?"];

    setup() {
        this.ctl = this.props.controller;
        this.cs = useState(this.ctl.state);
        const draft = this.ctl.draft(this.props.order.id, this.props.line.id);
        const value = answerValue(this.props.line);
        this.local = useState({
            value: draft
                ? String(draft.raw ?? "")
                : value === null
                  ? ""
                  : String(value),
        });
    }

    get line() {
        return this.props.line;
    }

    get key() {
        return `${this.props.order.id}:${this.line.id}`;
    }

    isChosen(option) {
        return (
            this.value !== null &&
            this.value !== undefined &&
            Number(this.value) === option.id
        );
    }

    get value() {
        return answerValue(this.line);
    }

    get photos() {
        return linePhotos(this.line);
    }

    get error() {
        const draft = this.ctl.draft(this.props.order.id, this.line.id);
        return this.cs.lineErrors[this.key] || draft?.error || null;
    }

    get saving() {
        return Boolean(this.cs.saving[this.key]);
    }

    get unsent() {
        return Boolean(this.line.unsent);
    }

    get counter() {
        return `${[...this.local.value].length}/${this.line.max_length || 500}`;
    }

    get photoNotice() {
        return (
            this.cs.settings.photo_notice ||
            String(
                _t(
                    "Photograph only the equipment and the work done. Avoid people or personal documents in the picture."
                )
            )
        );
    }

    get photoCountText() {
        return sprintf(String(_t("%(n)s of at most %(max)s photos")), {
            n: this.photos.length,
            max: this.line.photo_max || 3,
        });
    }

    photoSrc(photo) {
        if (photo.url) {
            return photo.url;
        }
        return this.ctl.localPhotoUrl(photo.client_id || photo.id);
    }

    tap(value) {
        this.ctl.answer(this.props.order.id, this.line.id, value);
    }

    clear() {
        this.local.value = "";
        this.ctl.answer(this.props.order.id, this.line.id, null);
    }

    onInput(ev) {
        this.local.value = ev.target.value;
        this.ctl.typeAnswer(this.props.order.id, this.line.id, ev.target.value);
    }

    onBlur() {
        this.ctl.flushTyping();
    }

    async onFiles(ev) {
        const files = [...(ev.target.files || [])];
        ev.target.value = "";
        for (const file of files) {
            await this.ctl.addPhoto(this.props.order.id, this.line.id, file);
        }
    }

    removePhoto(photo) {
        this.ctl.removePhoto(
            this.props.order.id,
            this.line.id,
            photo.client_id && photo.local ? photo.client_id : photo.id
        );
    }
}
