on run
  set RS to character id 30
  set FS to character id 31
  tell application "Microsoft Word"
    set d to active document
    set out to "DOC" & FS & (name of d) & RS
    set n to count of footnotes of d
    set out to out & "FOOTNOTES" & FS & n & RS
    repeat with i from 1 to n
      set t to ""
      try
        set t to content of text object of footnote i of d
      end try
      set out to out & "FOOTNOTE" & FS & i & FS & t & RS
    end repeat
    set m to count of endnotes of d
    set out to out & "ENDNOTES" & FS & m & RS
    repeat with i from 1 to m
      set t to ""
      try
        set t to content of text object of endnote i of d
      end try
      set out to out & "ENDNOTE" & FS & i & FS & t & RS
    end repeat
    return out
  end tell
end run
