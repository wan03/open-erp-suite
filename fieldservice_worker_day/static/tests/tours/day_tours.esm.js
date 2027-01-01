/* Copyright 2027 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Browser tours 50-58 of specs/fieldservice_worksheet.md, and the journey
 * through both halves of the module (issue #335), run on a phone sized screen
 * by tests/test_day_screen_tours.py against the real server.
 */

import {registry} from "@web/core/registry";

import {dayNetwork} from "./day_network.esm";

const tours = registry.category("web_tour.tours");

// --- Helpers -----------------------------------------------------------------

function line(label) {
    return `.o_fsm_day_line:has(.o_fsm_day_line_label:contains("${label}"))`;
}

function card(name) {
    return `.o_fsm_day_card:has(.o_fsm_day_card_title:contains("${name}"))`;
}

const Q1 = line("¿El equipo enciende?");
const Q2 = line("Presión de refrigerante");
const Q3 = line("Estado del filtro");
const Q4 = line("Foto del filtro dañado");
const Q5 = line("Observaciones");

function status(text) {
    return {
        content: `Status line: ${text}`,
        trigger: `.o_fsm_day_status:contains("${text}")`,
    };
}

function block() {
    return {
        content: "The phone loses its signal",
        trigger: ".o_fsm_day",
        run() {
            dayNetwork.block();
        },
    };
}

function unblock() {
    return {
        content: "The phone has signal again",
        trigger: ".o_fsm_day",
        run() {
            dayNetwork.unblock();
        },
    };
}

function reload() {
    return {
        content: "The page is reloaded",
        trigger: ".o_fsm_day",
        run() {
            window.location.reload();
        },
        expectUnloadPage: true,
    };
}

function openOrder(name) {
    return [
        {
            content: `Open ${name}`,
            trigger: `${card(name)} a.o_fsm_day_card_open`,
            run: "click",
        },
        {
            content: `${name} is open`,
            trigger: `.o_fsm_day_order_title:contains("${name}")`,
        },
    ];
}

function backToDay() {
    return [
        {
            content: "Back to the day",
            trigger: ".o_fsm_day_order .o_fsm_day_back",
            run: "click",
        },
        {content: "The day list", trigger: ".o_fsm_day_list"},
    ];
}

function tapYes(lineSelector) {
    return [
        {
            content: "Tap «Sí»",
            trigger: `${lineSelector} .o_fsm_day_yes_no button:contains("Sí")`,
            run: "click",
        },
        {
            content: "«Sí» is chosen",
            trigger: `${lineSelector} .o_fsm_day_yes_no button.active:contains("Sí")`,
        },
    ];
}

function chooseOption(lineSelector, label) {
    return [
        {
            content: `Choose «${label}»`,
            trigger: `${lineSelector} .o_fsm_day_option:contains("${label}") input`,
            run: "click",
        },
        {
            content: `«${label}» is chosen`,
            trigger: `${lineSelector} .o_fsm_day_option_checked:contains("${label}")`,
        },
    ];
}

function typeIn(selector, text) {
    return [
        {content: `Type «${text}»`, trigger: selector, run: `edit ${text}`},
        {
            content: "Leave the field",
            trigger: selector,
            run() {
                this.anchor.blur();
            },
        },
    ];
}

/** Draws a stroke on the signature pad with pointer events, as a finger does. */
async function drawSignature(canvas) {
    const box = canvas.getBoundingClientRect();
    const common = {
        bubbles: true,
        cancelable: true,
        isPrimary: true,
        pointerId: 1,
        pointerType: "touch",
    };
    const at = (x, y, buttons) => ({
        ...common,
        buttons,
        clientX: box.left + x * box.width,
        clientY: box.top + y * box.height,
    });
    canvas.dispatchEvent(new PointerEvent("pointerdown", at(0.1, 0.5, 1)));
    const points = [
        [0.2, 0.3],
        [0.3, 0.7],
        [0.45, 0.35],
        [0.6, 0.65],
        [0.75, 0.4],
        [0.9, 0.55],
    ];
    for (const [x, y] of points) {
        await new Promise((resolve) => setTimeout(resolve, 20));
        window.dispatchEvent(new PointerEvent("pointermove", at(x, y, 1)));
    }
    window.dispatchEvent(new PointerEvent("pointerup", at(0.9, 0.55, 0)));
}

function sign(name) {
    return [
        {
            content: "Open «Firma del cliente»",
            trigger: ".o_fsm_day_open_signature",
            run: "click",
        },
        {
            content: "The statement is shown",
            trigger: ".o_fsm_day_signature_statement",
        },
        {
            content: "Name of the signer",
            trigger: ".o_fsm_day_signer_name",
            run: `edit ${name}`,
        },
        {
            content: "The customer signs",
            trigger: ".o_fsm_day_pad_canvas",
            async run() {
                await drawSignature(this.anchor);
            },
        },
        {
            content: "Tap «Aceptar firma»",
            trigger: ".o_fsm_day_accept_signature:enabled",
            run: "click",
        },
        {
            content: "Back on the order, signed",
            trigger: `.o_fsm_day_signed:contains("${name}")`,
        },
    ];
}

function completeOrder() {
    return [
        {
            content: "Tap «Completar orden»",
            trigger: ".o_fsm_day_complete_button:enabled",
            run: "click",
        },
        {
            content: "Confirm",
            trigger: ".o_fsm_day_confirm button:contains(Aceptar)",
            run: "click",
        },
    ];
}

/**
 * R62: an interval under one minute is «Muy corto» and gives no timesheet
 * line. The work on site lasts a minute of real time, on the phone's clock
 * and on the server's alike.
 */
function workForAMinute() {
    // R62: shorter than a minute is «too short» and logs no time. A step
    // may last at most 60 s, so the minute is two steps of 31 s.
    return [1, 2].map((half) => ({
        content: `The work on site takes a minute (${half}/2)`,
        trigger: ".o_fsm_day_timer_action:contains(Pausar)",
        timeout: 45000,
        async run() {
            await new Promise((resolve) => setTimeout(resolve, 31000));
        },
    }));
}

function understoodLocation() {
    return {
        content: "The location notice: «Entendido»",
        trigger: ".o_fsm_day_location_notice button:contains(Entendido)",
        run: "click",
    };
}

function answerO1Online() {
    return [
        ...tapYes(Q1),
        ...typeIn(`${Q2} input`, "245.5"),
        ...chooseOption(Q3, "Limpio"),
        status("Todo enviado"),
    ];
}

/** A test image of 2400 x 1800 pixels, made here (no file from anywhere). */
async function testPhoto() {
    const canvas = document.createElement("canvas");
    canvas.width = 2400;
    canvas.height = 1800;
    const context = canvas.getContext("2d");
    context.fillStyle = "#7a9";
    context.fillRect(0, 0, 2400, 1800);
    context.fillStyle = "#333";
    context.fillRect(600, 450, 1200, 900);
    const blob = await new Promise((resolve) => canvas.toBlob(resolve, "image/png"));
    return new File([blob], "filtro.png", {type: "image/png"});
}

/** Signs out and in through Community's session endpoints, inside the tour. */
async function rpc(url, params) {
    const response = await fetch(url, {
        method: "POST",
        headers: {"Content-Type": "application/json"},
        body: JSON.stringify({jsonrpc: "2.0", method: "call", params}),
    });
    const body = await response.json();
    if (body.error) {
        throw new Error(`${url}: ${body.error.data?.message || body.error.message}`);
    }
    return body.result;
}

async function signInAs(login) {
    const {db} = await rpc("/web/session/get_session_info", {});
    await rpc("/web/session/authenticate", {db, login, password: login});
}

// --- Tours -------------------------------------------------------------------

// Runs without the server API: the first opening on a phone with no signal.
tours.add("fsm_day_first_open_offline", {
    steps: () => [
        {content: "The page is there", trigger: ".o_fsm_day"},
        block(),
        reload(),
        {
            content: "R93: the first opening needs a connection",
            trigger:
                '.o_fsm_day_first_offline:contains("Necesita conexión la primera vez que abre su jornada en este teléfono.")',
        },
        unblock(),
    ],
});

// 50: a normal day.
tours.add("fsm_day_50_normal_day", {
    steps: () => [
        {
            content: "«Hoy»",
            trigger:
                '.o_fsm_day_section_today h2:contains("Hoy") ~ .o_fsm_day_card:has(.o_fsm_day_card_title:contains("09:00 OS-0101")) ~ .o_fsm_day_card:has(.o_fsm_day_card_title:contains("11:00 OS-0102")) ~ .o_fsm_day_card:has(.o_fsm_day_card_title:contains("13:00 OS-0105"))',
        },
        {
            content: "OS-0105 as support",
            trigger: `.o_fsm_day_section_today ${card("OS-0105")} .o_fsm_day_role:contains("Apoyo")`,
        },
        {
            content: "«Atrasadas»",
            trigger: `.o_fsm_day_section_late h2:contains("Atrasadas") ~ ${card("OS-0104")}`,
        },
        ...openOrder("OS-0101"),
        {
            content: "Tap «Iniciar»",
            trigger: ".o_fsm_day_timer_action:contains(Iniciar)",
            run: "click",
        },
        understoodLocation(),
        {content: "The time runs", trigger: ".o_fsm_day_timer_action:contains(Pausar)"},
        ...tapYes(Q1),
        ...typeIn(`${Q2} input`, "245.5"),
        ...chooseOption(Q3, "Limpio"),
        {
            content: "Search a material",
            trigger: ".o_fsm_day_material_search",
            run: "edit Filtro",
        },
        {
            content: "Choose «Filtro de aire 20x25»",
            trigger: '.o_fsm_day_product:contains("Filtro de aire 20x25")',
            run: "click",
        },
        {
            content: "Quantity 1",
            trigger: ".o_fsm_day_material_qty_input",
            run: "edit 1",
        },
        {content: "Add it", trigger: ".o_fsm_day_add_material:enabled", run: "click"},
        {
            content: "The material is listed",
            trigger: '.o_fsm_day_material:contains("Filtro de aire 20x25")',
        },
        ...workForAMinute(),
        ...sign("Pedro Almonte"),
        ...completeOrder(),
        status("Todo enviado"),
        ...backToDay(),
        {content: "«Completadas hoy»", trigger: ".o_fsm_day_done_toggle", run: "click"},
        {
            content: "OS-0101 is completed today",
            trigger: `.o_fsm_day_section_done ${card("OS-0101")}`,
        },
    ],
});

// 51: the signal is lost in the middle of an answer.
tours.add("fsm_day_51_signal_lost", {
    steps: () => [
        ...openOrder("OS-0102"),
        block(),
        ...tapYes(Q1),
        ...typeIn(`${Q5} textarea`, "Compresor con ruido"),
        status("Sin conexión — 2 por enviar"),
        {
            content: "Q1 not sent",
            trigger: `${Q1} .o_fsm_day_unsent:contains("Sin enviar")`,
        },
        {
            content: "Q5 not sent",
            trigger: `${Q5} .o_fsm_day_unsent:contains("Sin enviar")`,
        },
        reload(),
        {
            content: "Still offline, with the date of the data",
            trigger:
                '.o_fsm_day_offline:contains("Sin conexión. Datos del 15/03/2027 a las 08:00.")',
        },
        {
            content: "Q1 is still «Sí»",
            trigger: `${Q1} .o_fsm_day_yes_no button.active:contains("Sí")`,
        },
        {
            content: "Q5 is still there",
            trigger: `${Q5} textarea`,
            run() {
                if (this.anchor.value !== "Compresor con ruido") {
                    throw new Error(`Q5 reads «${this.anchor.value}»`);
                }
            },
        },
        unblock(),
        status("Todo enviado"),
        ...typeIn(`${Q2} input`, "700"),
        {
            content: "R54: the limits are checked on the phone",
            trigger: `${Q2} .o_fsm_day_error:contains("El valor debe estar entre 0 y 600 psi.")`,
        },
        status("Todo enviado"),
    ],
});

// 52: the answer to a photo is lost on the way back.
tours.add("fsm_day_52_photo_cut_off", {
    steps: () => [
        ...openOrder("OS-0101"),
        ...chooseOption(Q3, "Dañado"),
        {
            content: "The photo question appears",
            trigger: `${Q4} .o_fsm_day_photo_notice`,
        },
        status("Todo enviado"),
        {
            content: "The answer to the next request will be lost",
            trigger: Q4,
            run() {
                dayNetwork.dropNextResponse();
            },
        },
        {
            content: "Add a photo from the gallery",
            trigger: `${Q4} .o_fsm_day_choose_photo`,
            async run() {
                const input = this.anchor.querySelector("input[type=file]");
                const transfer = new DataTransfer();
                transfer.items.add(await testPhoto());
                input.files = transfer.files;
                input.dispatchEvent(new Event("change", {bubbles: true}));
            },
        },
        {content: "The photo is shown", trigger: `${Q4} .o_fsm_day_photo`},
        status("Todo enviado"),
        {content: "Sent", trigger: `${Q4}:not(:has(.o_fsm_day_unsent))`},
    ],
});

// 53: the signature is collected without signal.
tours.add("fsm_day_53_signature_offline", {
    steps: () => [
        ...openOrder("OS-0101"),
        ...answerO1Online(),
        block(),
        ...sign("Pedro Almonte"),
        ...completeOrder(),
        {
            content: "Completed, to be sent",
            trigger: '.o_fsm_day_completion_queued:contains("Completada — por enviar")',
        },
        reload(),
        {
            content: "Still completed, to be sent",
            trigger: '.o_fsm_day_completion_queued:contains("Completada — por enviar")',
        },
        {
            content: "Still signed",
            trigger: '.o_fsm_day_signed:contains("Pedro Almonte")',
        },
        ...backToDay(),
        {
            content: "The card says it too",
            trigger: `${card("OS-0101")} .o_fsm_day_card_status:contains("Completada — por enviar")`,
        },
        unblock(),
        status("Todo enviado"),
        {content: "«Completadas hoy»", trigger: ".o_fsm_day_done_toggle", run: "click"},
        {
            content: "OS-0101 is completed today",
            trigger: `.o_fsm_day_section_done ${card("OS-0101")}`,
        },
    ],
});

// 54: a change after signing.
tours.add("fsm_day_54_change_after_signing", {
    steps: () => [
        ...openOrder("OS-0101"),
        ...answerO1Online(),
        ...sign("Pedro Almonte"),
        status("Todo enviado"),
        ...typeIn(`${Q5} textarea`, "Se cambió el filtro"),
        {
            content: "R73: the signature no longer matches",
            trigger:
                '.o_fsm_day_signature_outdated:contains("La firma ya no corresponde porque hubo cambios después de firmar. Pida al cliente que firme de nuevo.")',
        },
        {
            content: "A new signature is needed",
            trigger: '.o_fsm_day_blockers li:contains("Falta la firma del cliente.")',
        },
    ],
});

// 55: the order is taken away while the phone is offline.
tours.add("fsm_day_55_order_taken_away", {
    steps: () => [
        ...openOrder("OS-0102"),
        block(),
        ...tapYes(Q1),
        {content: "Not sent", trigger: `${Q1} .o_fsm_day_unsent`},
        {
            content: "The office gives OS-0102 to Luis",
            trigger: ".o_fsm_day",
            async run() {
                await signInAs("marta.despacho");
                const [order] = await rpc(
                    "/web/dataset/call_kw/fsm.order/search_read",
                    {
                        model: "fsm.order",
                        method: "search_read",
                        args: [[["name", "=", "OS-0102"]], ["id"]],
                        kwargs: {},
                    }
                );
                const [luis] = await rpc(
                    "/web/dataset/call_kw/fsm.person/search_read",
                    {
                        model: "fsm.person",
                        method: "search_read",
                        args: [[["name", "=", "Luis Batista"]], ["id"]],
                        kwargs: {},
                    }
                );
                await rpc("/web/dataset/call_kw/fsm.order/write", {
                    model: "fsm.order",
                    method: "write",
                    args: [[order.id], {person_id: luis.id}],
                    kwargs: {},
                });
                await signInAs("ana.tecnico");
            },
        },
        unblock(),
        ...backToDay(),
        {
            content: "«No aplicados»",
            trigger: '.o_fsm_day_rejected_link:contains("No aplicados (1)")',
            run: "click",
        },
        {
            content: "R87: not her order",
            trigger:
                '.o_fsm_day_rejected_entry:contains("OS-0102") .o_fsm_day_rejected_message:contains("Esta orden no está asignada a usted.")',
        },
        {
            content: "«Entendido»",
            trigger: ".o_fsm_day_rejected_entry button:contains(Entendido)",
            run: "click",
        },
        {
            content: "Nothing left to review",
            trigger: ".o_fsm_day_rejected:not(:has(.o_fsm_day_rejected_entry))",
        },
        {content: "Back", trigger: ".o_fsm_day_rejected .o_fsm_day_back", run: "click"},
        {
            content: "OS-0102 is no longer today",
            trigger: `.o_fsm_day_section_today:has(${card("OS-0101")}):not(:has(${card("OS-0102")}))`,
        },
    ],
});

// 56: only her own orders (run as Luis).
tours.add("fsm_day_56_only_mine", {
    steps: () => [
        {content: "OS-0103", trigger: `.o_fsm_day_list ${card("OS-0103")}`},
        {content: "OS-0105", trigger: `.o_fsm_day_list ${card("OS-0105")}`},
        {
            content: "Nothing else",
            trigger: ".o_fsm_day_list",
            run() {
                const names = [
                    ...document.querySelectorAll(".o_fsm_day_card_title"),
                ].map((title) => title.textContent.trim().split(" ").pop());
                if (names.sort().join(",") !== "OS-0103,OS-0105") {
                    throw new Error(`Luis sees ${names.join(", ")}`);
                }
            },
        },
        {
            content: "Open OS-0101 by its address (its id is given by the test)",
            trigger: ".o_fsm_day_list",
            run() {
                const id = new URLSearchParams(window.location.search).get("o1");
                window.location.hash = `#/orden/${id}`;
            },
        },
        {
            content: "R39: not his order",
            trigger:
                '.o_fsm_day_not_own:contains("Esta orden no está asignada a usted.")',
        },
    ],
});

// 57: the session ended.
tours.add("fsm_day_57_session_ended", {
    steps: () => [
        ...openOrder("OS-0102"),
        block(),
        ...tapYes(Q1),
        ...chooseOption(Q3, "Sucio"),
        {content: "Two not sent", trigger: `${Q3} .o_fsm_day_unsent`},
        {
            content: "Her session ends on the server",
            trigger: ".o_fsm_day",
            async run() {
                await fetch("/web/session/logout?redirect=%2Fweb%2Flogin", {
                    redirect: "manual",
                });
            },
        },
        unblock(),
        {
            content: "R89: the session ended",
            trigger:
                '.o_fsm_day_session_expired:contains("Su sesión terminó. Entre de nuevo para enviar 2 cambios.")',
        },
        {
            content: "«Entrar»",
            trigger: ".o_fsm_day_session_expired a:contains(Entrar)",
            run: "click",
            expectUnloadPage: true,
        },
        {content: "Login", trigger: "input#login", run: "edit ana.tecnico"},
        {content: "Password", trigger: "input#password", run: "edit ana.tecnico"},
        {
            content: "Sign in",
            trigger: ".oe_login_form button[type=submit]",
            run: "click",
            expectUnloadPage: true,
        },
        {content: "Back on the day screen", trigger: ".o_fsm_day"},
        status("Todo enviado"),
    ],
});

// 58: the gates of the screen (the test runs it as SINP, then as ANA).
tours.add("fsm_day_58_not_linked", {
    steps: () => [
        {
            content: "R40: not linked to a worker",
            trigger:
                '.o_fsm_day_gate:contains("Su usuario no está vinculado a un técnico de servicio de campo. Pida a la oficina que lo vincule.")',
        },
    ],
});

tours.add("fsm_day_58_setup_incomplete", {
    steps: () => [
        {
            content: "R43: the company has not finished the setup",
            trigger:
                '.o_fsm_day_gate:contains("La empresa aún no completó la configuración de la jornada del técnico. Avise a su supervisor.")',
        },
    ],
});

// The journey through both halves (issue #335), nothing faked: ANA starts
// OS-0101, the connection is lost in the middle of an answer and of a photo,
// she reloads the page without signal, comes back, the customer signs and
// the order is completed. The test then shows it to the office.
tours.add("fsm_day_joined_journey", {
    steps: () => [
        ...openOrder("OS-0101"),
        {
            content: "The title: time and number",
            trigger: '.o_fsm_day_order_title:contains("09:00 OS-0101")',
        },
        {
            content: "Tap «Iniciar»",
            trigger: ".o_fsm_day_timer_action:contains(Iniciar)",
            run: "click",
        },
        understoodLocation(),
        {content: "The time runs", trigger: ".o_fsm_day_timer_action:contains(Pausar)"},
        ...tapYes(Q1),
        status("Todo enviado"),
        {
            content: "The answer to the next request will be lost",
            trigger: Q2,
            run() {
                dayNetwork.dropNextResponse();
            },
        },
        ...typeIn(`${Q2} input`, "245.5"),
        {
            content: "R84: the answer was lost on the way back",
            trigger: '.o_fsm_day_status:contains("Sin conexión — 1 por enviar")',
        },
        status("Todo enviado"),
        ...chooseOption(Q3, "Dañado"),
        status("Todo enviado"),
        {
            content: "The answer to the photo will be lost",
            trigger: `${Q4} .o_fsm_day_photo_notice`,
            run() {
                dayNetwork.dropNextResponse();
            },
        },
        {
            content: "Add a photo from the gallery",
            trigger: `${Q4} .o_fsm_day_choose_photo`,
            async run() {
                const input = this.anchor.querySelector("input[type=file]");
                const transfer = new DataTransfer();
                transfer.items.add(await testPhoto());
                input.files = transfer.files;
                input.dispatchEvent(new Event("change", {bubbles: true}));
            },
        },
        {
            content: "The photo reached the server, its answer was lost",
            trigger: '.o_fsm_day_status:contains("Sin conexión — 1 por enviar")',
        },
        block(),
        reload(),
        {
            content: "R93: without signal, the kept day",
            trigger:
                '.o_fsm_day_offline:contains("Sin conexión. Datos del 15/03/2027 a las 08:00.")',
        },
        {
            content: "The photo is still on the phone, not sent",
            trigger: `${Q4} .o_fsm_day_photo .o_fsm_day_unsent:contains("Sin enviar")`,
        },
        {
            content: "The pressure is still there",
            trigger: `${Q2} input`,
            run() {
                if (this.anchor.value !== "245.5") {
                    throw new Error(`Q2 reads «${this.anchor.value}»`);
                }
            },
        },
        ...workForAMinute(),
        unblock(),
        status("Todo enviado"),
        {content: "The photo is sent", trigger: `${Q4}:not(:has(.o_fsm_day_unsent))`},
        {
            content: "Search a material",
            trigger: ".o_fsm_day_material_search",
            run: "edit Filtro",
        },
        {
            content: "Choose «Filtro de aire 20x25»",
            trigger: '.o_fsm_day_product:contains("Filtro de aire 20x25")',
            run: "click",
        },
        {
            content: "Quantity 1",
            trigger: ".o_fsm_day_material_qty_input",
            run: "edit 1",
        },
        {content: "Add it", trigger: ".o_fsm_day_add_material:enabled", run: "click"},
        status("Todo enviado"),
        ...sign("Pedro Almonte"),
        status("Todo enviado"),
        ...completeOrder(),
        status("Todo enviado"),
        ...backToDay(),
        {content: "«Completadas hoy»", trigger: ".o_fsm_day_done_toggle", run: "click"},
        {
            content: "OS-0101 is completed today",
            trigger: `.o_fsm_day_section_done ${card("OS-0101")}`,
        },
    ],
});
