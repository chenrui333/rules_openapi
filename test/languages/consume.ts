import { Widget, WidgetFromJSON, WidgetToJSON, instanceOfWidget } from "./client/models";

const widget: Widget = { serial: "ABC", note: null };
const serial: string = widget.serial;
// @ts-expect-error serial is required
const invalid: Widget = { note: null };
// @ts-expect-error only note accepts null
const nullSerial: Widget = { serial: null };
// @ts-expect-error note is not numeric
const numericNote: Widget = { serial, note: 123 };

if (instanceOfWidget(invalid)) {
    throw new Error("accepted a widget without a serial");
}
for (const value of [widget, { serial }, { serial, note: "ready" }]) {
    const decoded = WidgetFromJSON(value);
    if (!instanceOfWidget(decoded) || decoded.serial !== serial ||
        JSON.stringify(WidgetToJSON(decoded)) !== JSON.stringify(value)) {
        throw new Error(`failed to round-trip ${JSON.stringify(value)}`);
    }
}
