/*
    Copyright 2026 open-erp-suite contributors
    License LGPL-3.0 or later (https://www.gnu.org/licenses/lgpl).

    Issue #309: when the files are searched by their text, the list and
    kanban views of the files say how many files the search could not read,
    counting only files the user may open (the server counts them).
*/
import {Component, onWillStart, onWillUpdateProps, useState} from "@odoo/owl";
import {FileKanbanRenderer} from "@dms/js/views/file_kanban_renderer.esm";
import {FileListRenderer} from "@dms/js/views/file_list_renderer.esm";
import {_t} from "@web/core/l10n/translation";
import {useService} from "@web/core/utils/hooks";

export class DmsUnreadNotice extends Component {
    static template = "dms_file_search.UnreadNotice";
    static props = {list: Object};

    setup() {
        this.orm = useService("orm");
        this.state = useState({count: 0});
        onWillStart(() => this.load(this.props.list.domain));
        onWillUpdateProps((nextProps) => this.load(nextProps.list.domain));
    }

    async load(domain) {
        const key = JSON.stringify(domain);
        if (key === this.domainKey) {
            return;
        }
        this.domainKey = key;
        const count = await this.orm.call("dms.file", "get_not_indexed_count", [
            domain,
        ]);
        this.state.count = count || 0;
    }

    get message() {
        if (this.state.count === 1) {
            return _t(
                "1 file you can open could not be read: the search cannot look inside it."
            );
        }
        return _t(
            "%s files you can open could not be read: the search cannot look inside them.",
            this.state.count
        );
    }
}

FileListRenderer.components = {...FileListRenderer.components, DmsUnreadNotice};
FileKanbanRenderer.components = {...FileKanbanRenderer.components, DmsUnreadNotice};
