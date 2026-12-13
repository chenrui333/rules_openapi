import demo.model.Widget;

class Main {
    public static void main(String[] args) {
        Widget widget = new Widget();
        widget.serial = "123";
        System.out.println(Widget.MARKER + ":" + widget.serial);
    }
}
