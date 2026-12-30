/* Answers one question on the session bus: where is the mouse pointer? */
const {Gio} = imports.gi;

const INTERFACE = `
<node>
  <interface name="org.joemascot.Pointer">
    <method name="Get">
      <arg type="i" direction="out" name="x"/>
      <arg type="i" direction="out" name="y"/>
    </method>
  </interface>
</node>`;

class Extension {
    enable() {
        this._bus = Gio.DBusExportedObject.wrapJSObject(INTERFACE, this);
        this._bus.export(Gio.DBus.session, '/org/joemascot/Pointer');
    }

    disable() {
        this._bus.unexport();
        this._bus = null;
    }

    Get() {
        const [x, y] = global.get_pointer();
        return [x, y];
    }
}

function init() {
    return new Extension();
}
