/**
 * Registers the day screen's service worker (spec R99) and activates a new
 * version only when the outbox is empty and no field has focus; the page is
 * then reloaded by the new version.
 */

export function registerServiceWorker(
    controller,
    boot,
    container = navigator.serviceWorker
) {
    if (!container || !boot.service_worker) {
        return;
    }
    const check = () => controller.updates.tryActivate();
    container
        .register(boot.service_worker, {scope: boot.scope})
        .then((registration) => {
            controller.updates.registration = registration;
            registration.addEventListener("updatefound", () => {
                const worker = registration.installing;
                worker?.addEventListener("statechange", () => {
                    if (worker.state === "installed") {
                        check();
                    }
                });
            });
            check();
        })
        .catch(() => {
            // Without a service worker the page still works online.
        });
    container.addEventListener("controllerchange", () => {
        if (controller.updates.activated) {
            window.location.reload();
        }
    });
}
