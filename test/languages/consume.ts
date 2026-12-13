import type { Widget } from "./models";

const widget: Widget = { serial: "ABC", note: null };
const serial: string = widget.serial;
// @ts-expect-error serial is required
const invalid: Widget = { note: null };
