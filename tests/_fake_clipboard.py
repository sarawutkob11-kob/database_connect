"""In-memory clipboard for Tk tests (T36).

The Windows clipboard is shared by the whole machine, so a test that does
clipboard_clear/append and reads the value back fails randomly when another
process writes the clipboard at the same time. ``install(root)`` replaces the
Tcl-level ``clipboard`` command, ``selection get -selection CLIPBOARD`` and
``::tk::GetSelection ... CLIPBOARD`` in the root's interpreter with a version
that keeps the value in a Tcl variable. Because it is done at the Tcl level,
both Python calls (root.clipboard_get/append/clear) and Tk's own class
bindings (<<Copy>>/<<Cut>>/<<Paste>>, Ctrl+V dispatch) use it. PRIMARY
selection and every other selection subcommand still go to the real Tk.
"""

_TCL = r"""
namespace eval ::fakeclip {
    variable data ""
    variable has 0
}
proc ::fakeclip::get {} {
    variable data
    variable has
    if {!$has} {
        error "CLIPBOARD selection doesn't exist or form \"STRING\" not defined"
    }
    return $data
}
rename ::clipboard ::fakeclip::real_clipboard
rename ::selection ::fakeclip::real_selection
rename ::tk::GetSelection ::fakeclip::real_GetSelection

proc ::clipboard {args} {
    set sub [lindex $args 0]
    set rest [lrange $args 1 end]
    switch -- $sub {
        clear {
            set ::fakeclip::data ""
            set ::fakeclip::has 0
            return ""
        }
        append {
            set i 0
            set n [llength $rest]
            while {$i < $n} {
                set a [lindex $rest $i]
                if {$a eq "--"} { incr i; break }
                if {$a in {-displayof -format -type}} { incr i 2; continue }
                break
            }
            set ::fakeclip::data "$::fakeclip::data[lindex $rest $i]"
            set ::fakeclip::has 1
            return ""
        }
        get {
            return [::fakeclip::get]
        }
        default {
            return [uplevel 1 [list ::fakeclip::real_clipboard {*}$args]]
        }
    }
}

proc ::selection {args} {
    if {[lindex $args 0] eq "get"} {
        set i [lsearch -exact $args -selection]
        if {$i >= 0 && [lindex $args [expr {$i + 1}]] eq "CLIPBOARD"} {
            return [::fakeclip::get]
        }
    }
    return [uplevel 1 [list ::fakeclip::real_selection {*}$args]]
}

proc ::tk::GetSelection {w {sel PRIMARY}} {
    if {$sel eq "CLIPBOARD"} {
        return [::fakeclip::get]
    }
    return [::fakeclip::real_GetSelection $w $sel]
}
"""


def install(root) -> None:
    """Make ``root``'s Tcl interpreter use an in-memory clipboard (idempotent)."""
    if root.tk.call("info", "commands", "::fakeclip::get"):
        return
    root.tk.eval(_TCL)
