-- osascript read.applescript /absolute/path/OOWord-NN-original.docx|-copy.docx open|close
-- open: opens one file of this check read-only and prints what Word counts in it.
-- close: closes it without saving.
on run argv
	set {posixName, actionName} to argv
	set AppleScript's text item delimiters to "/"
	set fileTitle to last text item of posixName
	set AppleScript's text item delimiters to ""
	if fileTitle does not start with "OOWord-" then error "Only the files of this check"
	set targetFile to (POSIX file posixName) as alias
	with timeout of 40 seconds
		tell application "Microsoft Word"
			if actionName is "close" then
				close document fileTitle saving no
				return "closed; open documents: " & (count documents)
			end if
			if (count documents) > 0 then error "Another document is open"
			open targetFile read only true add to recent files false
			set d to document fileTitle
			set out to "opened"
			set out to out & " | pages " & (compute statistics d statistic statistic pages)
			set out to out & " | paragraphs " & (count paragraphs of d)
			set out to out & " | tables " & (count tables of d)
			set out to out & " | sections " & (count sections of d)
			set out to out & " | shapes " & (count shapes of d)
			set out to out & " | inline shapes " & (count inline shapes of d)
			set out to out & " | fields " & (count fields of d)
			set out to out & " | comments " & (count Word comments of d)
			set out to out & " | revisions " & (count revisions of d)
			set out to out & " | protection " & (protection type of d as text)
			return out
		end tell
	end timeout
end run
