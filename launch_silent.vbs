Set fso = CreateObject("Scripting.FileSystemObject")
Set shell = CreateObject("WScript.Shell")

rootDir = fso.GetParentFolderName(WScript.ScriptFullName)
pythonw = rootDir & "\venv\Scripts\pythonw.exe"

If Not fso.FileExists(pythonw) Then
    MsgBox "Virtual environment not found. Please run setup.bat first.", vbExclamation, "SysGebra"
    WScript.Quit 1
End If

shell.CurrentDirectory = rootDir
shell.Run """" & pythonw & """ -m sysgebra.app", 0, False
