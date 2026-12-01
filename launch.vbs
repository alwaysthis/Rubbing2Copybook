Option Explicit
Dim shell, fso, folder, python, script, command, result
Set shell = CreateObject("WScript.Shell")
Set fso = CreateObject("Scripting.FileSystemObject")
folder = fso.GetParentFolderName(WScript.ScriptFullName)
script = fso.BuildPath(folder, "tools\launch_app.pyw")
python = fso.BuildPath(folder, ".venv\Scripts\pythonw.exe")
If Not fso.FileExists(python) Then python = "pythonw.exe"
shell.CurrentDirectory = folder
command = Chr(34) & python & Chr(34) & " " & Chr(34) & script & Chr(34)
On Error Resume Next
result = shell.Run(command, 0, False)
If Err.Number <> 0 Then
    MsgBox "Unable to start Python. Install Python and the dependencies, or create a .venv in the project folder.", 16, "Rubbing2Copybook"
End If
