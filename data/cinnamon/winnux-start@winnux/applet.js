// Winnux Start: the Start button for Cinnamon. Opens the Winnux Start menu next to the
// button and owns the Super key (it takes the place of Cinnamon's Menu applet).
const Applet = imports.ui.applet;
const Main = imports.ui.main;
const {Gio, GLib, St} = imports.gi;

const BUS = 'org.winnux.StartMenu';
const PATH = '/org/winnux/StartMenu';
const IFACE = 'org.winnux.StartMenu';
const WMCLASS = 'winnux-startmenu';
const BUTTONS = '/usr/share/winnux-startmenu/buttons';

function configHome() {
    return GLib.getenv('XDG_CONFIG_HOME') || GLib.build_filenamev([GLib.get_home_dir(), '.config']);
}

function readJson(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        if (ok)
            return JSON.parse(imports.byteArray.toString(bytes));
    } catch (e) {}
    return {};
}

function buttonSettings() {
    const sys = readJson('/etc/winnux-startmenu/defaults.json');
    const user = readJson(GLib.build_filenamev([configHome(), 'winnux-startmenu', 'settings.json']));
    const pick = (k, d) => (k in user ? user[k] : (k in sys ? sys[k] : d));
    const text = pick('button_text', 'Start');
    const controls = Object.assign({}, sys.controls || {}, user.controls || {});
    const delay = pick('hover_delay', 400);
    return {style: pick('button_style', 'winnux'), image: pick('button_image', ''),
        text: typeof text === 'string' && text ? text.slice(0, 20) : 'Start',
        hover: (controls.hover || 'nothing') !== 'nothing',
        delay: typeof delay === 'number' ? Math.max(50, Math.min(2000, delay)) : 400};
}

function exists(path) {
    return typeof path === 'string' && path.startsWith('/') && GLib.file_test(path, GLib.FileTest.IS_REGULAR);
}

class WinnuxStartApplet extends Applet.TextIconApplet {
    constructor(metadata, orientation, panelHeight, instanceId) {
        super(orientation, panelHeight, instanceId);
        this._orientation = orientation;
        this._hotkey = `winnux-start-${instanceId}`;
        this._shiftHotkey = `winnux-start-shift-${instanceId}`;
        this._iconPath = `${metadata.path}/icon.svg`;
        this._look = '';
        this._visible = false;
        this._hoverId = 0;
        this._syncLook();
        // Controls "resting the pointer on the Start button".
        this.actor.connect('enter-event', () => {
            this._cancelHover();
            const b = buttonSettings();
            if (b.hover && !this._visible) {
                this._hoverId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, b.delay, () => {
                    this._hoverId = 0;
                    if (!this._visible)
                        this._activate('hover');
                    return GLib.SOURCE_REMOVE;
                });
            }
        });
        this.actor.connect('leave-event', () => this._cancelHover());
        this.set_applet_tooltip('Start');
        Main.keybindingManager.addHotKey(this._hotkey, 'Super_L::Super_R', () => this._activate('super'));
        Main.keybindingManager.addHotKey(this._shiftHotkey, '<Shift>Super_L', () => this._activate('shift_super'));
        this._monitors = [];
        for (const file of [GLib.build_filenamev([configHome(), 'winnux-startmenu', 'settings.json']),
            '/etc/winnux-startmenu/defaults.json']) {
            try {
                const m = Gio.File.new_for_path(file).monitor_file(Gio.FileMonitorFlags.NONE, null);
                m.connect('changed', () => this._syncLook());
                this._monitors.push(m);
            } catch (e) {}
        }
        this._visId = Gio.DBus.session.signal_subscribe(BUS, IFACE, 'VisibilityChanged', PATH, null,
            Gio.DBusSignalFlags.NONE, (c, s, p, i, n, params) => this._onVisible(params.deep_unpack()[0]));
    }

    // Winnux logo, Aero orb, Classic (logo + "Start"), Metro or a picture of your own.
    _syncLook() {
        const b = buttonSettings();
        const look = JSON.stringify(b);
        if (look === this._look)
            return;
        this._look = look;
        let path = this._iconPath;
        if (b.style === 'custom' && exists(b.image))
            path = b.image;
        else if (['aero', 'classic', 'metro'].includes(b.style) && exists(`${BUTTONS}/${b.style}.svg`))
            path = `${BUTTONS}/${b.style}.svg`;
        this.set_applet_icon_path(path);
        this.set_applet_label(b.style === 'classic' ? b.text : '');
    }

    on_applet_clicked(event) {
        let input = 'click';
        try {
            if (event && event.get_button() === 2)
                input = 'middle_click';
            else if (event && (event.get_state() & imports.gi.Clutter.ModifierType.SHIFT_MASK))
                input = 'shift_click';
        } catch (e) {}
        this._activate(input);
    }

    _cancelHover() {
        if (this._hoverId)
            GLib.source_remove(this._hoverId);
        this._hoverId = 0;
    }

    on_applet_middle_clicked(event) {
        this._activate('middle_click');
    }

    on_orientation_changed(orientation) {
        this._orientation = orientation;
    }

    on_applet_removed_from_panel() {
        Main.keybindingManager.removeHotKey(this._hotkey);
        Main.keybindingManager.removeHotKey(this._shiftHotkey);
        this._cancelHover();
        for (const m of this._monitors)
            m.cancel();
        this._monitors = [];
        if (this._visId)
            Gio.DBus.session.signal_unsubscribe(this._visId);
        this._visId = 0;
    }

    _activate(input) {
        const [x, y] = this.actor.get_transformed_position();
        const [w, h] = this.actor.get_transformed_size();
        const edge = {[St.Side.TOP]: 'top', [St.Side.BOTTOM]: 'bottom', [St.Side.LEFT]: 'left',
            [St.Side.RIGHT]: 'right'}[this._orientation] || 'bottom';
        const anchor = JSON.stringify({x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h), edge});
        Gio.DBus.session.call(BUS, PATH, IFACE, 'Activate', new GLib.Variant('(ss)', [anchor, input]), null,
            Gio.DBusCallFlags.NO_AUTO_START, 2000, null, (conn, res) => {
                let result = '';
                try {
                    result = conn.call_finish(res).deep_unpack()[0];
                } catch (e) {
                    try {
                        Gio.Subprocess.new(['winnux-startmenu', '--toggle', '--input', input, '--anchor', anchor],
                            Gio.SubprocessFlags.NONE);
                    } catch (e2) {
                        global.logError(`winnux-start: ${e2}`);
                    }
                    return;
                }
                // "The desktop's own menu": Cinnamon's menu applet is gone from the
                // panel, so open the window overview (Scale) instead.
                if (result === 'desktop' && Main.overview)
                    Main.overview.toggle();
            });
    }

    _onVisible(visible) {
        this._visible = visible;
        if (visible)
            this.actor.add_style_pseudo_class('checked');
        else
            this.actor.remove_style_pseudo_class('checked');
        if (!visible)
            return;
        for (const actor of global.get_window_actors()) {
            const win = actor.get_meta_window();
            if ((win.get_wm_class() || '').toLowerCase() === WMCLASS) {
                Main.activateWindow(win, global.get_current_time());
                break;
            }
        }
    }
}

function main(metadata, orientation, panelHeight, instanceId) {
    return new WinnuxStartApplet(metadata, orientation, panelHeight, instanceId);
}
