
export default class WinnuxStartMenuExtension extends Extension {
    enable() {
        this._core = new WinnuxStartCore(this.path);
        this._core.enable();
    }

    disable() {
        this._core?.disable();
        this._core = null;
    }
}
