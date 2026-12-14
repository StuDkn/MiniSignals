;;; Load Mini Signals from the VirtualBox shared folder (Windows guest)
(setq *MS-ROOT* "//VBOXSVR/Mini_Signals/")
(load (strcat *MS-ROOT* "CADCraft/MiniSignals.lsp"))
