def E(id, cat, event, fmt, fields=None, det="det", silent="", note="", regex=None,
      src=None, effect=None, alts=None, versions_note="", scope="message"):
    return dict(id=id, cat=cat, event=event, fmt=fmt, fields=fields or [], det=det,
                silent=silent, note=note, regex=regex, src=src or [], effect=effect or {},
                alts=alts or [], versions_note=versions_note, scope=scope)
