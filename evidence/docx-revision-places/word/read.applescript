-- osascript read.applescript /absolute/path/OOPlaces-NAME.docx header|notes accept|reject
--     Opens one synthetic copy read-only, accepts or rejects its revisions in
--     memory, prints the version and the text, and closes without saving.
-- osascript read.applescript /absolute/path/OOPlaces-NAME.docx save /absolute/path/OOPlaces-NEW.docx
--     Opens the copy and lets Word write it, revisions pending, under a new name.
on run argv
    set {posixName, storyName, actionName} to argv
    set AppleScript's text item delimiters to "/"
    set fileTitle to last text item of posixName
    set newTitle to last text item of actionName
    set AppleScript's text item delimiters to ""
    if fileTitle does not start with "OOPlaces-" then error "Only the synthetic copies of this check"
    if storyName is "save" and newTitle does not start with "OOPlaces-" then error "Only a new synthetic copy"
    set targetFile to (POSIX file posixName) as alias
    with timeout of 60 seconds
        tell application "Microsoft Word"
            if exists document fileTitle then error "Already open"
            open targetFile read only (storyName is not "save") add to recent files false
            set theDocument to document fileTitle
            try
                set appVersion to version
                if storyName is "save" then
                    save as theDocument file name actionName file format format document default add to recent files false
                    close document newTitle saving no
                    return appVersion
                end if
                if actionName is "accept" then accept all revisions theDocument
                if actionName is "reject" then reject all revisions theDocument
                if storyName is "header" then
                    set storyText to content of text object of (get header (section 1 of theDocument) index header footer primary)
                else
                    set storyText to (content of text object of footnote 1 of theDocument) & " | " & (content of text object of footnote 2 of theDocument)
                end if
                close theDocument saving no
                return appVersion & linefeed & storyText
            on error message number code
                try
                    close theDocument saving no
                end try
                error message number code
            end try
        end tell
    end timeout
end run
