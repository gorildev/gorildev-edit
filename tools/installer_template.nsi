[% extends "pyapp.nsi" %]

[% block install_shortcuts %]
[[ super() ]]
  ; Masaüstü kısayolu
  [% for scname, sc in ib.shortcuts.items() %]
  CreateShortCut "$DESKTOP\[[scname]].lnk" "[[sc['target'] ]]" '[[ sc['parameters'] ]]' "$INSTDIR\[[ sc['icon'] ]]"
  [% endfor %]
[% endblock install_shortcuts %]

[% block uninstall_shortcuts %]
[[ super() ]]
  [% for scname in ib.shortcuts %]
  Delete "$DESKTOP\[[scname]].lnk"
  [% endfor %]
[% endblock uninstall_shortcuts %]
