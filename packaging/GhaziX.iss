[Setup]
AppId=GhaziX.Browser.MAK
AppName=GhaziX Browser
AppVersion=1.0.0
AppPublisher=Muhammad Ammar Khan
AppVerName=GhaziX Browser 1.0.0
VersionInfoVersion=1.0.0.6
VersionInfoProductVersion=1.0.0.6
VersionInfoProductTextVersion=1.0.0
VersionInfoDescription=GhaziX Browser Setup
ArchitecturesAllowed=x64os
ArchitecturesInstallIn64BitMode=x64os
MinVersion=10.0
DefaultDirName={localappdata}\Programs\GhaziX
DefaultGroupName=GhaziX Browser
PrivilegesRequired=lowest
DisableWelcomePage=no
DisableDirPage=no
DisableProgramGroupPage=yes
WizardStyle=modern dark
SetupIconFile=..\assets\icons\GhaziX.ico
UninstallDisplayIcon={app}\GhaziX.exe
InfoBeforeFile=..\release-final\THIRD_PARTY_NOTICES.txt
OutputDir=..\release-final
OutputBaseFilename=GhaziX-Setup-1.0.0-x64
Compression=lzma2/fast
SolidCompression=yes
CloseApplications=no
RestartApplications=no

[Messages]
WelcomeLabel1=Welcome to GhaziX Browser
WelcomeLabel2=Your Privacy. Your Power.%n%nDeveloped by Muhammad Ammar Khan at Superior University.%n%nThis wizard installs the 64-bit university edition for your Windows account. Close GhaziX before continuing. Local AI is optional.

[Tasks]
Name: "desktopicon"; Description: "Create a &desktop shortcut"; Flags: unchecked

[Files]
Source: "..\dist-final\GhaziX\*"; DestDir: "{app}"; Flags: ignoreversion recursesubdirs createallsubdirs

[Icons]
Name: "{userprograms}\GhaziX Browser"; Filename: "{app}\GhaziX.exe"; WorkingDir: "{app}"
Name: "{userdesktop}\GhaziX Browser"; Filename: "{app}\GhaziX.exe"; WorkingDir: "{app}"; Tasks: desktopicon

[Run]
Filename: "{app}\GhaziX.exe"; Description: "Launch GhaziX Browser"; Flags: nowait postinstall skipifsilent unchecked

[Code]
procedure InitializeWizard;
begin
  WizardForm.WelcomePage.Color := $00151111;
  WizardForm.WelcomeLabel1.Font.Color := $004943FF;
  WizardForm.WelcomeLabel2.Font.Color := clWhite;
  WizardForm.FinishedPage.Color := $00151111;
  WizardForm.FinishedHeadingLabel.Font.Color := $004943FF;
  WizardForm.FinishedLabel.Font.Color := clWhite;
  WizardForm.RunList.Color := $00151111;
  WizardForm.RunList.Font.Color := clWhite;
end;
