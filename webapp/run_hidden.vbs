Set WshShell = CreateObject("WScript.Shell")
WshShell.CurrentDirectory = "C:\Users\123123\AgentWork\hansung_yt\webapp"
WshShell.Run """C:\Users\123123\AppData\Local\Programs\Python\Python313\pythonw.exe"" -X utf8 ensure_server.py", 0, False
