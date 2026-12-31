; Welldome Vision - instalador para Windows (Inno Setup 6.3+)
; Compilar:  ISCC.exe /DVISION_VERSION=1.1.0 /DBUNDLE_DIR=..\dist\bundle installer\welldome-vision.iss
; Uso:       WelldomeVision-Setup.exe                              (assistente: pede o codigo do painel)
;            WelldomeVision-Setup.exe /VERYSILENT /CODE=ABCD1234   (instalacao silenciosa em massa)
;            /CURRENTUSER = sem administrador (inicia quando o usuario entra no Windows)
;            /DATADIR=D:\Pasta = guarda token e logs em outra pasta (opcional)

#ifndef VISION_VERSION
  #define VISION_VERSION "1.1.0"
#endif
#ifndef BUNDLE_DIR
  #define BUNDLE_DIR "..\dist\bundle"
#endif
#ifndef WELLDOME_API
  #define WELLDOME_API "https://api.welldome.pro"
#endif

[Setup]
AppId={{6C1E3E0A-4B5D-4E0B-9A57-7D0D4F7D2A11}
AppName=Welldome Vision
AppVersion={#VISION_VERSION}
AppPublisher=Welldome
AppPublisherURL=https://welldome.pro
DefaultDirName={autopf}\WelldomeVision
DisableProgramGroupPage=yes
DisableDirPage=auto
PrivilegesRequired=admin
PrivilegesRequiredOverridesAllowed=commandline dialog
ArchitecturesAllowed=x64compatible
ArchitecturesInstallIn64BitMode=x64compatible
Compression=lzma2/max
SolidCompression=yes
WizardStyle=modern
OutputDir=..\dist\Output
OutputBaseFilename=WelldomeVision-Setup
SetupLogging=yes
UninstallDisplayName=Welldome Vision
CloseApplications=no
RestartApplications=no

[Languages]
Name: "brazilianportuguese"; MessagesFile: "compiler:Languages\BrazilianPortuguese.isl"

[Files]
Source: "{#BUNDLE_DIR}\*"; DestDir: "{app}"; Flags: recursesubdirs createallsubdirs ignoreversion
Source: "pair-web.ps1"; DestDir: "{tmp}"; Flags: dontcopy

[Icons]
Name: "{autoprograms}\Welldome Vision\Conectar ao Welldome"; Filename: "{app}\pair.cmd"; WorkingDir: "{app}"
Name: "{autoprograms}\Welldome Vision\Ver registro (log)"; Filename: "{sys}\notepad.exe"; Parameters: """{code:DataRoot}\logs\agent.log"""

[UninstallDelete]
Type: filesandordirs; Name: "{app}"

[UninstallRun]
Filename: "powershell.exe"; Parameters: "-NoProfile -ExecutionPolicy Bypass -File ""{app}\unregister-task.ps1"" -Root ""{app}"""; Flags: runhidden waituntilterminated; RunOnceId: "RemoverTarefa"

[Code]
var
  CodePage: TInputQueryWizardPage;
  Pareado: Boolean;

function DataRoot(Param: String): String;
begin
  if ExpandConstant('{param:DATADIR|}') <> '' then
    Result := ExpandConstant('{param:DATADIR|}')
  else if IsAdminInstallMode then
    Result := ExpandConstant('{commonappdata}\WelldomeVision')
  else
    Result := ExpandConstant('{localappdata}\WelldomeVision');
end;

function CodigoDeLinhaDeComando(): String;
begin
  Result := Uppercase(Trim(ExpandConstant('{param:CODE|}')));
end;

function JaPareado(): Boolean;
begin
  Result := FileExists(DataRoot('') + '\data\agent.json');
end;

function LimparCodigo(const S: String): String;
var
  I: Integer;
  C: String;
begin
  Result := '';
  for I := 1 to Length(S) do
  begin
    C := Uppercase(Copy(S, I, 1));
    if ((C >= 'A') and (C <= 'Z')) or ((C >= '0') and (C <= '9')) then
      Result := Result + C;
  end;
end;

// Troca o codigo por um token (PowerShell, sem depender do Python ainda nao instalado). Devolve a mensagem do servidor se falhar.
function PararComCodigo(const Codigo: String; var Mensagem: String): Boolean;
var
  Rc: Integer;
  Arq: String;
  Txt: AnsiString;
begin
  ExtractTemporaryFile('pair-web.ps1');
  Arq := DataRoot('') + '\data\pair_result.txt';
  ForceDirectories(DataRoot('') + '\data');
  DeleteFile(Arq);
  Exec('powershell.exe',
    '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{tmp}\pair-web.ps1') + '" -Code ' + Codigo +
    ' -DataDir "' + DataRoot('') + '\data" -Api "{#WELLDOME_API}" -Version "{#VISION_VERSION}"',
    '', SW_HIDE, ewWaitUntilTerminated, Rc);
  Mensagem := 'Nao foi possivel conectar ao Welldome.';
  if LoadStringFromFile(Arq, Txt) then
    if Trim(String(Txt)) <> '' then
      Mensagem := Trim(String(Txt));
  Result := (Rc = 0) and JaPareado();
end;

procedure InitializeWizard();
begin
  CodePage := CreateInputQueryPage(wpSelectDir, 'Conectar ao Welldome',
    'Digite o código de pareamento',
    'No Welldome, abra Central da Oficina > Câmera de entrada > Conectar. ' +
    'Aparece um código de 8 letras (vale por 15 minutos). Digite-o abaixo.');
  CodePage.Add('Código:', False);
  CodePage.Edits[0].MaxLength := 12;
end;

function ShouldSkipPage(PageID: Integer): Boolean;
begin
  Result := False;
  if PageID = CodePage.ID then
    Result := (CodigoDeLinhaDeComando() <> '') or JaPareado();
end;

function NextButtonClick(CurPageID: Integer): Boolean;
var
  Codigo, Msg: String;
begin
  Result := True;
  if CurPageID = CodePage.ID then
  begin
    Codigo := LimparCodigo(CodePage.Edits[0].Text);
    CodePage.Edits[0].Text := Codigo;
    if Length(Codigo) <> 8 then
    begin
      MsgBox('O código tem 8 letras/números. Confira no painel do Welldome.', mbError, MB_OK);
      Result := False;
      Exit;
    end;
    WizardForm.Cursor := crHourGlass;
    try
      Pareado := PararComCodigo(Codigo, Msg);
    finally
      WizardForm.Cursor := crDefault;
    end;
    if not Pareado then
    begin
      MsgBox(Msg + #13#10#13#10 + 'Confira o código (ou gere um novo no painel) e tente de novo.', mbError, MB_OK);
      Result := False;
    end;
  end;
end;

function PrepareToInstall(var NeedsRestart: Boolean): String;
var
  Rc: Integer;
  Msg: String;
begin
  Result := '';
  // instalacao silenciosa com /CODE=: confirma o codigo antes de copiar qualquer arquivo
  if (not Pareado) and (not JaPareado()) and (CodigoDeLinhaDeComando() <> '') then
  begin
    Pareado := PararComCodigo(LimparCodigo(CodigoDeLinhaDeComando()), Msg);
    if not Pareado then
    begin
      Result := Msg;
      Exit;
    end;
  end;
  Pareado := Pareado or JaPareado();
  // atualizacao: para o agente antigo antes de trocar os arquivos
  if FileExists(ExpandConstant('{app}\stop-agent.ps1')) then
    Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\stop-agent.ps1') + '" -Root "' + ExpandConstant('{app}') + '"',
      '', SW_HIDE, ewWaitUntilTerminated, Rc);
end;

procedure EscreverConfiguracao();
var
  Modo, Raiz, S: String;
begin
  if IsAdminInstallMode then Modo := 'admin' else Modo := 'user';
  Raiz := DataRoot('');
  ForceDirectories(Raiz + '\data');
  ForceDirectories(Raiz + '\logs');
  S := 'set "DATA_DIR=' + Raiz + '\data"' + #13#10 +
       'set "LOG_FILE=' + Raiz + '\logs\agent.log"' + #13#10 +
       'set "VISION_VERSION={#VISION_VERSION}"' + #13#10 +
       'set "WELLDOME_API={#WELLDOME_API}"' + #13#10 +
       'set "INSTALL_MODE=' + Modo + '"' + #13#10;
  SaveStringToFile(ExpandConstant('{app}\settings.cmd'), S, False);
end;

procedure CurStepChanged(CurStep: TSetupStep);
var
  Modo: String;
  Rc: Integer;
begin
  if CurStep <> ssPostInstall then Exit;
  EscreverConfiguracao();
  // registra a tarefa que mantem o agente rodando (inicia com o Windows) e ja o inicia
  if IsAdminInstallMode then Modo := 'admin' else Modo := 'user';
  WizardForm.StatusLabel.Caption := 'Configurando a inicialização automática...';
  Exec('powershell.exe', '-NoProfile -ExecutionPolicy Bypass -File "' + ExpandConstant('{app}\register-task.ps1') + '" -Mode ' + Modo + ' -Root "' + ExpandConstant('{app}') + '"',
    '', SW_HIDE, ewWaitUntilTerminated, Rc);
end;

procedure CurPageChanged(CurPageID: Integer);
begin
  if CurPageID = wpFinished then
  begin
    if Pareado then
      WizardForm.FinishedLabel.Caption := 'O Welldome Vision foi instalado e conectado. Ele inicia sozinho com o computador. ' +
        'Volte ao painel do Welldome: o computador deve aparecer como "online" em alguns instantes.'
    else
      WizardForm.FinishedLabel.Caption := 'O Welldome Vision foi instalado, mas ainda NÃO está conectado ao Welldome. ' +
        'Gere um código no painel e abra, no menu Iniciar, Welldome Vision > Conectar ao Welldome.';
  end;
end;

procedure CurUninstallStepChanged(CurUninstallStep: TUninstallStep);
begin
  if CurUninstallStep = usPostUninstall then
    DelTree(DataRoot(''), True, True, True);
end;
