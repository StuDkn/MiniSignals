"""The Enter key on the number pad, which Linux and the Mac tell apart from the main one."""
import tkinter as tk


def number_pad(root):
    """Make it do what the main Enter key does, in every window of this program."""
    def enter(e):
        try:
            top = e.widget.winfo_toplevel()
            if e.widget.winfo_class() != "Text" and not e.widget.bind("<KP_Enter>") and not top.bind("<KP_Enter>"):     # it has its own use there
                e.widget.event_generate("<Return>")
        except (AttributeError, tk.TclError):
            pass                                  # the window closed, or it is not one of ours
    root.bind_all("<KP_Enter>", enter)
