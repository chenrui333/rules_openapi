import demo.model.Owner;
import demo.model.Widget;

class Main {
    public static void main(String[] args) {
        Widget widget = new Widget();
        widget.serial = "123";
        try {
            widget.validate();
            throw new AssertionError("missing owner was accepted");
        } catch (NullPointerException expected) {
            if (!"owner".equals(expected.getMessage())) throw expected;
        }
        widget.owner = new Owner();
        widget.owner.id = 42L;
        widget.validate();
        widget.owner.validate();
        System.out.println(Widget.MARKER + ":" + widget.serial + ":" + widget.owner.id);
    }
}
