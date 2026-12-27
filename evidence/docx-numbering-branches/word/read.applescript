-- osascript read.applescript /absolute/path/OOBranches-NAME.docx
-- Opens one synthetic copy read-only, prints the version and, for each paragraph
-- of the main text with a list, the marker Word shows, a tab and its text. Closes
-- without saving.
on run argv
    set posixName to item 1 of argv
    set AppleScript's text item delimiters to "/"
    set fileTitle to last text item of posixName
    set AppleScript's text item delimiters to ""
    if fileTitle does not start with "OOBranches-" then error "Only the synthetic copies of this check"
    set targetFile to (POSIX file posixName) as alias
    with timeout of 60 seconds
        tell application "Microsoft Word"
            if exists document fileTitle then error "Already open"
            open targetFile read only true add to recent files false
            set theDocument to document fileTitle
            try
                set resultText to version
                repeat with position from 1 to (count paragraphs of theDocument)
                    set theRange to text object of paragraph position of theDocument
                    set markerText to list string of list format of theRange
                    if markerText is missing value then set markerText to ""
                    set resultText to resultText & linefeed & markerText & tab & (content of theRange)
                end repeat
                close theDocument saving no
                return resultText
            on error message number code
                close theDocument saving no
                error message number code
            end try
        end tell
    end timeout
end run
