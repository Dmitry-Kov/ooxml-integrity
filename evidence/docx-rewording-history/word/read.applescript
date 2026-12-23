-- osascript read.applescript /absolute/path/OOHistory-NAME.docx header|footnote|endnote accept|reject
-- Opens one synthetic copy read-only, accepts or rejects its revisions in
-- memory, prints the version and the story's text, and closes without saving.
on run argv
    set {posixName, storyName, actionName} to argv
    set AppleScript's text item delimiters to "/"
    set fileTitle to last text item of posixName
    set AppleScript's text item delimiters to ""
    if fileTitle does not start with "OOHistory-" then error "Only the synthetic copies of this check"
    set targetFile to (POSIX file posixName) as alias
    with timeout of 60 seconds
        tell application "Microsoft Word"
            if exists document fileTitle then error "Already open"
            open targetFile read only true add to recent files false
            set theDocument to document fileTitle
            try
                if actionName is "accept" then accept all revisions theDocument
                if actionName is "reject" then reject all revisions theDocument
                if storyName is "header" then
                    set storyText to content of text object of (get header (section 1 of theDocument) index header footer primary)
                else if storyName is "footnote" then
                    if (count footnotes of theDocument) is 0 then
                        set storyText to ""
                    else
                        set storyText to content of text object of footnote (count footnotes of theDocument) of theDocument
                    end if
                else
                    if (count endnotes of theDocument) is 0 then
                        set storyText to ""
                    else
                        set storyText to content of text object of endnote 1 of theDocument
                    end if
                end if
                if storyText is missing value then set storyText to ""
                set appVersion to version
                close theDocument saving no
                return appVersion & linefeed & storyText
            on error message number code
                close theDocument saving no
                error message number code
            end try
        end tell
    end timeout
end run
