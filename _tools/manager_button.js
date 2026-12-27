import { app } from "../../scripts/app.js";
import { api } from "../../scripts/api.js";

function toast(severity, detail) {
    app.extensionManager?.toast?.add({ severity, summary: "ComfyUI-Manager", detail, life: 4000 });
}

// same request as the classic Manager "vacuum" buttons (free_models in comfyui_manager/js/common.js)
async function freeModels(clearCache) {
    try {
        const res = await api.fetchApi("/free", {
            method: "POST",
            headers: { "Content-Type": "application/json" },
            body: JSON.stringify(clearCache ? { unload_models: true, free_memory: true } : { unload_models: true }),
        });
        if (res.status !== 200) throw new Error("HTTP " + res.status);
        toast("success", clearCache ? "Models and node cache cleared (VRAM + RAM)." : "Models unloaded.");
    } catch (e) {
        console.warn("[AcademiaSD] /free failed", e);
        toast("error", "Could not free the memory: " + e.message);
    }
}

function openClassicManager() {
    try {
        const cmd = app.extensionManager?.command;
        if (cmd?.execute) { cmd.execute("Comfy.Manager.Menu.ToggleVisibility"); return; }
    } catch (e) { console.warn("[AcademiaSD] command failed", e); }
    const legacy = [...document.querySelectorAll(".comfy-menu button")].find(b => b.textContent.trim() === "Manager");
    if (legacy) legacy.click();
}

app.registerExtension({
    name: "AcademiaSD.ManagerButton",
    actionBarButtons: [{
        icon: "pi pi-th-large",
        label: "Manager",
        tooltip: "ComfyUI-Manager",
        onClick: openClassicManager,
    }, {
        icon: "pi pi-eject",
        label: "Unload",
        tooltip: "Unload Models",
        onClick: () => freeModels(false),
    }, {
        icon: "pi pi-trash",
        label: "Clear cache",
        tooltip: "Free model and node cache",
        onClick: () => freeModels(true),
    }],
});
