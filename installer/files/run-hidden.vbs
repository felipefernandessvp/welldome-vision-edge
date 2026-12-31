' Inicia o run.cmd sem janela (usado pela tarefa agendada)
Set fso = CreateObject("Scripting.FileSystemObject")
Set sh = CreateObject("WScript.Shell")
pasta = fso.GetParentFolderName(WScript.ScriptFullName)
sh.Run "cmd.exe /c """ & pasta & "\run.cmd""", 0, True
