// ---- Winnux Start Menu: shared core (GNOME 40-50). Concatenated with a header that
// ---- defines GObject, Gio, GLib, St, Clutter, Main and PanelMenu.
const WSM_BUS = 'org.winnux.StartMenu';
const WSM_PATH = '/org/winnux/StartMenu';
const WSM_IFACE = 'org.winnux.StartMenu';
const WSM_WMCLASS = 'winnux-startmenu';
const WSM_BUTTONS = '/usr/share/winnux-startmenu/buttons';

function wsmConfigHome() {
    return GLib.getenv('XDG_CONFIG_HOME') || GLib.build_filenamev([GLib.get_home_dir(), '.config']);
}

function wsmReadJson(path) {
    try {
        const [ok, bytes] = GLib.file_get_contents(path);
        if (ok) {
            // TextDecoder arrived in GJS 1.70; GNOME 40 still needs imports.byteArray.
            const text = typeof TextDecoder !== 'undefined'
                ? new TextDecoder().decode(bytes) : imports.byteArray.toString(bytes);
            return JSON.parse(text);
        }
    } catch (e) {}
    return {};
}

function wsmSettings() {
    const sys = wsmReadJson('/etc/winnux-startmenu/defaults.json');
    const user = wsmReadJson(GLib.build_filenamev([wsmConfigHome(), 'winnux-startmenu', 'settings.json']));
    const pick = (k, d) => (k in user ? user[k] : (k in sys ? sys[k] : d));
    const text = pick('button_text', 'Start');
    const controls = Object.assign({}, sys.controls || {}, user.controls || {});
    const delay = pick('hover_delay', 400);
    return {
        hover: (controls.hover || 'nothing') !== 'nothing',
        hotCorner: (controls.hot_corner || 'nothing') !== 'nothing',
        hoverDelay: typeof delay === 'number' ? Math.max(50, Math.min(2000, delay)) : 400,
        superKey: pick('super_key', 'startmenu') === 'startmenu',
        startButton: pick('start_button', true) !== false,
        buttonStyle: pick('button_style', 'winnux'),
        buttonImage: pick('button_image', ''),
        buttonText: typeof text === 'string' && text ? text.slice(0, 20) : 'Start',
    };
}

function wsmFileExists(path) {
    return typeof path === 'string' && path.startsWith('/') && GLib.file_test(path, GLib.FileTest.IS_REGULAR);
}

const WinnuxStartButton = GObject.registerClass(
class WinnuxStartButton extends PanelMenu.Button {
    _init(core, path) {
        super._init(0.0, 'Start', true);
        this._core = core;
        this._path = path;
        this._box = new St.BoxLayout({style_class: 'winnux-start-box'});
        this.add_child(this._box);
        this.add_style_class_name('winnux-start-button');
        this._look = '';
        this._hoverId = 0;
        this.connect('enter-event', () => {
            this._cancelHover();
            if (this._core._settings.hover && !this._core._visible) {
                this._hoverId = GLib.timeout_add(GLib.PRIORITY_DEFAULT, this._core._settings.hoverDelay, () => {
                    this._hoverId = 0;
                    if (!this._core._visible)
                        this._core.activate(this, 'hover');
                    return GLib.SOURCE_REMOVE;
                });
            }
            return Clutter.EVENT_PROPAGATE;
        });
        this.connect('leave-event', () => {
            this._cancelHover();
            return Clutter.EVENT_PROPAGATE;
        });
        this.connect('destroy', () => this._cancelHover());
    }

    _cancelHover() {
        if (this._hoverId)
            GLib.source_remove(this._hoverId);
        this._hoverId = 0;
    }

    // Winnux (symbolic, follows the panel colour), Aero orb, Classic (logo + text),
    // Metro, or a picture of the user's own.
    sync(settings) {
        const look = JSON.stringify([settings.buttonStyle, settings.buttonImage, settings.buttonText]);
        if (look === this._look)
            return;
        this._look = look;
        this._box.destroy_all_children();
        let style = settings.buttonStyle;
        let file = null;
        if (style === 'custom' && wsmFileExists(settings.buttonImage))
            file = settings.buttonImage;
        else if (['aero', 'classic', 'metro'].includes(style) && wsmFileExists(`${WSM_BUTTONS}/${style}.svg`))
            file = `${WSM_BUTTONS}/${style}.svg`;
        else
            style = 'winnux';
        const icon = new St.Icon({
            gicon: Gio.icon_new_for_string(file || `${this._path}/winnux-start-symbolic.svg`),
            style_class: file ? `winnux-start-image winnux-start-${style}` : 'system-status-icon winnux-start-icon',
            y_align: Clutter.ActorAlign.CENTER,
        });
        this._box.add_child(icon);
        if (style === 'classic') {
            this._box.add_child(new St.Label({
                text: settings.buttonText, style_class: 'winnux-start-label', y_align: Clutter.ActorAlign.CENTER,
            }));
        }
        for (const s of ['winnux', 'aero', 'classic', 'metro', 'custom'])
            this.remove_style_class_name(`winnux-start-button-${s}`);
        this.add_style_class_name(`winnux-start-button-${style}`);
    }

    vfunc_event(event) {
        const t = event.type();
        if (t === Clutter.EventType.TOUCH_BEGIN) {
            this._core.activate(this, 'click');
            return Clutter.EVENT_STOP;
        }
        if (t === Clutter.EventType.BUTTON_PRESS) {
            const button = event.get_button();
            const shift = (event.get_state() & Clutter.ModifierType.SHIFT_MASK) !== 0;
            if (button === 3) {
                // Right click: Start Menu Settings (where Open-Shell puts its settings too).
                try {
                    Gio.Subprocess.new(['winnux-startmenu-settings'], Gio.SubprocessFlags.NONE);
                } catch (e) {
                    logError(e, 'winnux-startmenu');
                }
            } else {
                this._core.activate(this, button === 2 ? 'middle_click' : shift ? 'shift_click' : 'click');
            }
            return Clutter.EVENT_STOP;
        }
        return Clutter.EVENT_PROPAGATE;
    }
});

class WinnuxStartCore {
    constructor(path) {
        this._path = path;
        this._button = null;
        this._monitors = [];
        this._visible = false;
        this._corner = null;
        this._savedHotCorners = null;
    }

    enable() {
        this._settings = wsmSettings();
        this._syncButton();
        this._syncCorner();
        // Take over the Super key the way other menu extensions do: block the Shell's
        // own overlay-key handler and decide on every press ourselves.
        this._blocked = GObject.signal_handler_find(global.display, {signalId: 'overlay-key'});
        if (this._blocked)
            GObject.signal_handler_block(global.display, this._blocked);
        this._overlayId = global.display.connect('overlay-key', () => {
            if (this._settings.superKey)
                this.activate(this._button, 'super');
            else
                Main.overview.toggle();
        });
        this._visId = Gio.DBus.session.signal_subscribe(WSM_BUS, WSM_IFACE, 'VisibilityChanged',
            WSM_PATH, null, Gio.DBusSignalFlags.NONE, (c, s, p, i, n, params) => {
                this._onVisible(params.deep_unpack()[0]);
            });
        for (const file of [GLib.build_filenamev([wsmConfigHome(), 'winnux-startmenu', 'settings.json']),
            '/etc/winnux-startmenu/defaults.json']) {
            try {
                const m = Gio.File.new_for_path(file).monitor_file(Gio.FileMonitorFlags.NONE, null);
                m.connect('changed', () => {
                    this._settings = wsmSettings();
                    this._syncButton();
                    this._syncCorner();
                });
                this._monitors.push(m);
            } catch (e) {}
        }
    }

    disable() {
        if (this._overlayId)
            global.display.disconnect(this._overlayId);
        this._overlayId = 0;
        if (this._blocked)
            GObject.signal_handler_unblock(global.display, this._blocked);
        this._blocked = 0;
        if (this._visId)
            Gio.DBus.session.signal_unsubscribe(this._visId);
        this._visId = 0;
        for (const m of this._monitors)
            m.cancel();
        this._monitors = [];
        this._destroyButton();
        this._settings = {hotCorner: false};
        this._syncCorner();
    }

    // Hot corner (Controls): a small target in the top-left corner. GNOME's own hot
    // corner sits there too, so it is switched off while ours is on and put back after.
    _syncCorner() {
        const want = !!this._settings.hotCorner;
        const iface = new Gio.Settings({schema_id: 'org.gnome.desktop.interface'});
        if (want && !this._corner) {
            this._savedHotCorners = iface.get_boolean('enable-hot-corners');
            if (this._savedHotCorners)
                iface.set_boolean('enable-hot-corners', false);
            const mon = Main.layoutManager.primaryMonitor;
            this._corner = new Clutter.Actor({reactive: true, x: mon.x, y: mon.y, width: 2, height: 2});
            this._corner.connect('enter-event', () => {
                if (!this._visible && !Main.overview.visible)
                    this.activate(this._button, 'hot_corner');
                return Clutter.EVENT_STOP;
            });
            Main.layoutManager.addChrome(this._corner, {affectsInputRegion: true});
        } else if (!want && this._corner) {
            Main.layoutManager.removeChrome(this._corner);
            this._corner.destroy();
            this._corner = null;
            if (this._savedHotCorners)
                iface.set_boolean('enable-hot-corners', true);
            this._savedHotCorners = null;
        }
    }

    _syncButton() {
        if (this._settings.startButton && !this._button) {
            this._button = new WinnuxStartButton(this, this._path);
            Main.panel.addToStatusArea('winnux-start', this._button, 0, 'left');
        } else if (!this._settings.startButton) {
            this._destroyButton();
        }
        if (this._button)
            this._button.sync(this._settings);
    }

    _destroyButton() {
        if (this._button) {
            this._button.destroy();
            this._button = null;
        }
    }

    toggle(actor) {
        this.activate(actor, 'click');
    }

    // Ask the menu what this input does (Controls in Start Menu Settings): it opens or
    // closes the menu itself, or answers "desktop" for the GNOME overview.
    activate(actor, input) {
        let anchor = '';
        if (actor) {
            const [x, y] = actor.get_transformed_position();
            const [w, h] = actor.get_transformed_size();
            const mon = Main.layoutManager.findMonitorForActor(actor) || Main.layoutManager.primaryMonitor;
            const edge = y + h / 2 < mon.y + mon.height / 2 ? 'top' : 'bottom';
            anchor = JSON.stringify({
                x: Math.round(x), y: Math.round(y), w: Math.round(w), h: Math.round(h), edge,
            });
        }
        const overview = Main.overview.visible;
        Gio.DBus.session.call(WSM_BUS, WSM_PATH, WSM_IFACE, 'Activate', new GLib.Variant('(ss)', [anchor, input]),
            null, Gio.DBusCallFlags.NO_AUTO_START, 2000, null, (conn, res) => {
                let result = '';
                try {
                    result = conn.call_finish(res).deep_unpack()[0];
                } catch (e) {
                    // Not running yet (first login, or it crashed): start it.
                    const argv = ['winnux-startmenu', '--toggle', '--input', input];
                    if (anchor)
                        argv.push('--anchor', anchor);
                    try {
                        Gio.Subprocess.new(argv, Gio.SubprocessFlags.NONE);
                    } catch (e2) {
                        logError(e2, 'winnux-startmenu');
                    }
                    return;
                }
                if (result === 'desktop')
                    Main.overview.toggle();
                else if (result === 'shown' && overview)
                    Main.overview.hide();
            });
    }

    _onVisible(visible) {
        this._visible = visible;
        if (this._button) {
            if (visible)
                this._button.add_style_pseudo_class('active');
            else
                this._button.remove_style_pseudo_class('active');
        }
        if (!visible)
            return;
        // The menu was raised by a D-Bus call, which focus-stealing prevention would
        // otherwise ignore: hand it the keyboard focus ourselves.
        for (const actor of global.get_window_actors()) {
            const win = actor.get_meta_window();
            if ((win.get_wm_class() || '').toLowerCase() === WSM_WMCLASS) {
                win.make_above();
                Main.activateWindow(win);
                break;
            }
        }
    }
}
