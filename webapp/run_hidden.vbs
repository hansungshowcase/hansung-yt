Set fso = CreateObject("Scripting.FileSystemObject")
Set WshShell = CreateObject("WScript.Shell")
WebappDir = fso.GetParentFolderName(WScript.ScriptFullName)
WshShell.CurrentDirectory = WebappDir

' 현재 PC에 설치된 pythonw(또는 pyw)를 동적으로 찾아 창 없이 ensure_server.py 실행
PyCmd = "pythonw"
UserPy = WshShell.ExpandEnvironmentStrings("%LOCALAPPDATA%\Programs\Python")
If fso.FolderExists(UserPy) Then
    For Each subf In fso.GetFolder(UserPy).SubFolders
        If fso.FileExists(subf.Path & "\pythonw.exe") Then
            PyCmd = """" & subf.Path & "\pythonw.exe"""
            Exit For
        End If
    Next
End If

WshShell.Run PyCmd & " -X utf8 ensure_server.py", 0, False
