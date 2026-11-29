
class WinnuxStartMenuLegacy {
    enable() {
        this._core = new WinnuxStartCore(ExtensionUtils.getCurrentExtension().path);
        this._core.enable();
    }

    disable() {
        if (this._core)
            this._core.disable();
        this._core = null;
    }
}

function init() {
    return new WinnuxStartMenuLegacy();
}
