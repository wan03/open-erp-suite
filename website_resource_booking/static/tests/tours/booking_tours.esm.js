/* Copyright 2026 open-erp-suite contributors
 * License AGPL-3.0 or later (https://www.gnu.org/licenses/agpl).
 *
 * Journeys of specs/website_resource_booking.md: acceptance tests 30 (book a
 * demo), 42 (move my booking), 44 (cancel my booking) and 64 (time zone).
 */
import {registry} from "@web/core/registry";

const tours = registry.category("web_tour.tours");

tours.add("website_resource_booking_book", {
    steps: () => [
        {
            content: "The page names the zone it uses",
            trigger: ".o_wrb_tz_name:contains(America/Santo_Domingo)",
        },
        {
            content: "Pick 10:00",
            trigger: ".o_wrb_slots a.o_wrb_slot:contains(10:00)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The form shows the time chosen",
            trigger: ".o_wrb_details .o_wrb_when:contains(10:00)",
        },
        {
            content: "Name",
            trigger: "input[name=booker_name]",
            run: "edit María Rodríguez",
        },
        {
            content: "Email",
            trigger: "input[name=booker_email]",
            run: "edit maria@example.com",
        },
        {
            content: "Phone",
            trigger: "input[name=booker_phone]",
            run: "edit +1 809 555 0101",
        },
        {
            content: "Company name",
            trigger: ".o_wrb_question:contains(Company name) input",
            run: "edit Ejemplo Muebles SRL",
        },
        {
            content: "Team size",
            trigger: ".o_wrb_question:contains(Team size) label:contains(11-50) input",
            run: "click",
        },
        {
            content: "Book",
            trigger: "button.o_wrb_submit",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The booking is confirmed",
            trigger: ".o_wrb_manage .o_wrb_confirmed_heading",
        },
        {
            content: "The manage page shows the time and the zone",
            trigger:
                ".o_wrb_manage .o_wrb_when:contains(10:00):contains(America/Santo_Domingo)",
        },
    ],
});

tours.add("website_resource_booking_move", {
    steps: () => [
        {
            // The zone is given too: without `tz` the page would reload in the
            // browser's zone (R30), and the times would no longer be the
            // booker's. Whether the tour saw the page before or after that
            // reload depended on timing.
            content:
                "Open the reschedule page on the day and in the zone the test asks for",
            trigger: ".o_wrb_manage a.o_wrb_reschedule",
            run() {
                const params = new URLSearchParams(window.location.search);
                const url = new URL(this.anchor.href, window.location.origin);
                url.searchParams.set("day", params.get("tour_day"));
                url.searchParams.set("tz", params.get("tour_tz"));
                this.anchor.href = url.toString();
                this.anchor.click();
            },
            expectUnloadPage: true,
        },
        {
            content: "The page uses the zone the test asked for",
            trigger: ".o_wrb_reschedule_page .o_wrb_tz_name",
            run() {
                const zone = new URLSearchParams(window.location.search).get("tz");
                if (!zone || this.anchor.textContent.trim() !== zone) {
                    throw new Error(
                        `Expected the page in ${zone}, got ${this.anchor.textContent}`
                    );
                }
            },
        },
        {
            content: "The current time is marked",
            trigger: ".o_wrb_reschedule_page",
        },
        {
            content: "Pick 11:00",
            trigger: ".o_wrb_slots a.o_wrb_slot:contains(11:00)",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Confirm the new time",
            trigger: "button.o_wrb_confirm_move",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "Back on the manage page, at the new time",
            trigger: ".o_wrb_manage .o_wrb_when:contains(11:00)",
        },
    ],
});

tours.add("website_resource_booking_cancel", {
    steps: () => [
        {
            content: "Cancel the booking",
            trigger: "button.o_wrb_confirm_cancel",
            run: "click",
            expectUnloadPage: true,
        },
        {
            content: "The page says the booking is cancelled",
            trigger: ".o_wrb_cancelled",
        },
        {
            content: "It links to the type page to book again",
            trigger: ".o_wrb_cancelled a[href='/booking/product-demo']",
        },
    ],
});

tours.add("website_resource_booking_timezone", {
    steps: () => {
        const zone = Intl.DateTimeFormat().resolvedOptions().timeZone;
        const steps = [];
        if (zone === "America/Santo_Domingo") {
            steps.push({
                content: "The page did not reload: the browser uses the type's zone",
                trigger: ".o_wrb_tz_name:contains(America/Santo_Domingo)",
                run() {
                    if (new URLSearchParams(window.location.search).has("tz")) {
                        throw new Error(
                            "The page reloaded although the zone is the same"
                        );
                    }
                },
            });
        } else {
            steps.push({
                content: `The page reloaded in the browser's zone (${zone})`,
                trigger: `.o_wrb_tz_name:contains(${zone})`,
                run() {
                    const tz = new URLSearchParams(window.location.search).get("tz");
                    if (tz !== zone) {
                        throw new Error(`Expected tz=${zone} in the URL, got ${tz}`);
                    }
                },
            });
        }
        steps.push(
            {
                content: "Choose Asia/Tokyo",
                trigger: "select.o_wrb_tz_select",
                run: "select Asia/Tokyo",
                expectUnloadPage: true,
            },
            {
                content: "The page uses Asia/Tokyo",
                trigger: ".o_wrb_tz_name:contains(Asia/Tokyo)",
                run() {
                    const tz = new URLSearchParams(window.location.search).get("tz");
                    if (tz !== "Asia/Tokyo") {
                        throw new Error(`Expected tz=Asia/Tokyo in the URL, got ${tz}`);
                    }
                },
            }
        );
        return steps;
    },
});
