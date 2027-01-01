;;; ==========================================================================
;;;  Mini Signals for CADCraft
;;;  Port of the AutoCAD Mini Signals Lisp routines and MiniSignalVBA.dll
;;;  (c) Deakin Enterprises
;;;
;;;  Load with:   (load "/path/to/Mini_Signals/CADCraft/MiniSignals.lsp")
;;;  or let the Mini Signals ribbon app load it for you.
;;;
;;;  *MS-ROOT* is the Mini_Signals folder (with CADCraft, LineTypes, Icons ...).
;;;  Set it before loading if the folder lives somewhere else.
;;; ==========================================================================

(if (not *MS-ROOT*)
  (progn
    (princ "\nMini Signals: *MS-ROOT* is not set. Start the Mini Signals ribbon, or set it to the Mini_Signals folder")
    (princ "\n  e.g. (setq *MS-ROOT* \"D:/Mini_Signals/\") before loading this file.")
    (setq *MS-ROOT* "./")))
(if (/= (substr *MS-ROOT* (strlen *MS-ROOT*)) "/") (setq *MS-ROOT* (strcat *MS-ROOT* "/")))
(setq *MS-VERSION* "1.0 (CADCraft)")

(defun ms-path (rel) (strcat *MS-ROOT* rel))
(defun ms-lin () (ms-path "LineTypes/MiniSignals.lin"))

;;; --------------------------------------------------------------------------
;;;  Settings (CADCraft/MiniSignals.xml, same format as VBA/MiniSignals.xml)
;;; --------------------------------------------------------------------------

(defun ms-xml-file () (ms-path "CADCraft/MiniSignals.xml"))

(defun ms-xml-load (/ f l s)
  (setq s "")
  (if (setq f (open (ms-xml-file) "r"))
    (progn
      (while (setq l (read-line f)) (setq s (strcat s l "\n")))
      (close f)
    )
  )
  s
)

;; value of <key>...</key>, or nil
(defun ms-get (key / s a b)
  (setq s (ms-xml-load))
  (if (and (setq a (vl-string-search (strcat "<" key ">") s))
           (setq b (vl-string-search (strcat "</" key ">") s))
           (> b a))
    (substr s (+ a (strlen key) 3) (- b a (strlen key) 2))
  )
)

(defun ms-getd (key default / v) (if (setq v (ms-get key)) v default))
(defun ms-num (key default / v) (if (setq v (ms-get key)) (atof v) default))
(defun ms-bool (key) (= (strcase (ms-getd key "True")) "TRUE"))

;; "(3) Green" -> 3
(defun ms-colour (key default / v a b)
  (setq v (ms-get key))
  (if (and v (setq a (vl-string-search "(" v)) (setq b (vl-string-search ")" v)))
    (atoi (substr v (+ a 2) (- b a 1)))
    default
  )
)

;; drawing units per metre (UnitScaleValue in the DLL)
(defun ms-scale (/ u)
  (setq u (getvar "insunits"))
  (cond ((= u 4) 1000.0)          ; millimetres
        ((= u 5) 100.0)           ; centimetres
        ((= u 1) 39.37007874)     ; inches
        ((= u 2) 3.280839895)     ; feet
        (T 1.0))                  ; metres / unitless
)

;;; Functions the original Lisp called from the DLL
(defun ReturnScale () (ms-scale))
(defun ReturnSignalLayer () (ms-getd "SignalsLayer" "MS_Signals"))
(defun ReturnSignalColour () (ms-colour "SignalsColour" 5))
(defun ReturnPoleNumberLayer () (ms-getd "PoleNumberLayer" "MS_PoleNumber"))
(defun ReturnPoleNumberColour () (ms-colour "PoleNumberColour" 7))
(defun ReturnLiningLayer () (ms-getd "LiningLayer" "MS_Lines"))
(defun ReturnLiningColour () (ms-colour "LiningColour" 7))
;; colour of the yellow markings (yellow lines, bars, box junctions, tram studs), Lining settings
(defun ReturnYellowColour () (ms-colour "YellowColour" 52))
;; colour of the double red lines, Lining settings
(defun ReturnRedColour () (ms-colour "RedColour" 1))
(defun ReturnLoopLayer () (ms-getd "LoopLayer" "MS_Loops"))
(defun ReturnLoopColour () (ms-colour "LoopColour" 1))
(defun ReturnLableLayer () (ms-getd "LableLayer" "MS_LoopLabels"))
(defun ReturnLableColour () (ms-colour "LableColour" 1))
(defun ReturnLableSize () (ms-num "LableSize" 100.0))
(defun ReturnTMLayer () (ms-getd "TMLayer" "MS_Traffic Management"))
(defun ReturnSignsLayer () (ms-getd "SignsLayer" "MS_Signs"))
(defun ReturnTempSignsLayer () (ms-getd "TempSignsLayer" "MS_Temp Signs"))
(defun ReturnAdvisoryLayer () (ms-getd "AdvisorySignsLayer" "MS_Advisory Signs"))
(defun ReturnStagingLayer () (ms-getd "StagingLayer" "MS_Staging"))
(defun ReturnStagingColour () (ms-colour "StagingColour" 7))
(defun ReturnFurnitureLayer () (ms-getd "FurnitureLayer" "MS_Furniture"))
(defun ReturnFurnitureColour () (ms-colour "FurnitureColour" 7))
(defun ReturnLampLayer () (ms-getd "LampLayer" "MS_Lamp_Columns"))
(defun ReturnGlobeLayer () (ms-getd "GlobeLayer" "MS_Yellow_Globes"))
(defun ReturnDuctLayer () (ms-getd "DuctLayer" "MS_Ducting"))
(defun ReturnDuctColour () (ms-colour "DuctColour" 3))
(defun ReturnLoopLineWidth () (* (/ (ms-num "LoopLineWidth" 50.0) 1000.0) (ms-scale)))

;;; --------------------------------------------------------------------------
;;;  General sub routines (save / restore the drawing state)
;;; --------------------------------------------------------------------------

(defun oldstuff ()
  (setq temperr *error*)
  (setq oldecho (getvar "cmdecho"))
  (setq oldlayer (getvar "clayer"))
  (setq oldsnap (getvar "osmode"))
  (setq oldline (getvar "celtype"))
  (setq oldcolor (getvar "cecolor"))
  (setq oldplwidth (getvar "plinewid"))
  (setq oldstyle (getvar "textstyle"))
  (setq oldattreq (getvar "attreq"))
  (setq oldangbase (getvar "angbase") oldangdir (getvar "angdir"))
  (setq *error* trap1)
  (command "_.undo" "_BE")
)

;; picks on a kerb: no Center object snap, which would take a pick on an arc
;; kerb to the arc's centre (oldback and the error trap put osmode back)
(defun ms-kerb-snaps () (setvar "osmode" (logand (getvar "osmode") (~ 4))))

(defun ms-restore ()
  (setq *MS-U64* nil)                                     ; only the command just run was from the Urban 64 tab
  (if oldsnap (setvar "osmode" oldsnap))
  (if (and oldlayer (tblsearch "LAYER" oldlayer)) (setvar "clayer" oldlayer))
  (if oldcolor (setvar "cecolor" oldcolor))
  (if oldline (setvar "celtype" oldline))
  (if oldplwidth (setvar "plinewid" oldplwidth))
  (if (and oldstyle (tblsearch "STYLE" oldstyle)) (setvar "textstyle" oldstyle))
  (if oldattreq (setvar "attreq" oldattreq))
  (if oldangbase (setvar "angbase" oldangbase))
  (if oldangdir (setvar "angdir" oldangdir))
)

;; absolute angles (east = 0, anticlockwise), as the DLL used
(defun ms-abs-angles () (setvar "angbase" 0) (setvar "angdir" 0))

(defun oldback ()
  (ms-restore)
  (setq *error* temperr)
  (command "_.undo" "_E")
  (princ)
)

(defun trap1 (errmsg)
  (ms-restore)
  (command-s "_.undo" "_E")
  (setq *error* temperr)
  (if (not (wcmatch (strcase errmsg) "*CANCEL*,*QUIT*,*EXIT*"))
    (prompt (strcat "\nMini Signals: " errmsg)))
  (prompt "\nResetting System Variables ")
  (princ)
)

;; make the layer (if needed), set its colour and make it current
(defun ms-layer (name colour)
  (if (not (tblsearch "LAYER" name))
    (command "-layer" "make" name "color" (itoa colour) name "" )
    (command "-layer" "set" name "color" (itoa colour) name "")
  )
  (if (/= (strcase (getvar "clayer")) (strcase name)) (command "-layer" "set" name ""))
  (setvar "cecolor" "BYLAYER")
  (setvar "celtype" "Continuous")
)

(defun ms-textstyle ()
  (if (tblsearch "STYLE" "Mini_Signals_Arial") (setvar "textstyle" "Mini_Signals_Arial"))
)

(defun ms-load-ltype (a)
  (if (not (tblsearch "LTYPE" a))
    (command "-linetype" "load" a (ms-lin) "")
  )
)

;; geometry helpers
;; Older versions used LAST as a local variable; a command ended with Esc
;; could leave the built-in LAST function replaced by an entity. Put it back.
(if (not (member (type last) '(SUBR USUBR EXRXSUBR)))
  (defun last (l) (car (reverse l))))

(defun ms-2d (p) (list (car p) (cadr p)))
(defun ms-between (p1 p2 len) (polar (ms-2d p1) (angle (ms-2d p1) (ms-2d p2)) len))
(defun ms-deg (r) (/ (* r 180.0) pi))
(defun degrad (dd) (/ (* dd pi) 180.0))

(defun ms-pline-pts (e / d)
  (setq d (entget e))
  (if (= (cdr (assoc 0 d)) "LINE")
    (list (ms-2d (cdr (assoc 10 d))) (ms-2d (cdr (assoc 11 d))))
    (mapcar (function (lambda (x) (ms-2d (cdr x))))
            (vl-remove-if-not (function (lambda (x) (= (car x) 10))) d))
  )
)

;; length of a LINE or LWPOLYLINE, arcs included (replaces vla-get-length)
(defun ms-curve-length (e / d pts bul tot i p1 p2 c b th)
  (setq d (entget e) tot 0.0)
  (cond
   ((= (cdr (assoc 0 d)) "LINE")
    (distance (cdr (assoc 10 d)) (cdr (assoc 11 d))))
   ((= (cdr (assoc 0 d)) "ARC")
    (* (cdr (assoc 40 d)) (ms-arc-sweep (cdr (assoc 50 d)) (cdr (assoc 51 d)))))
   (T
    (progn
      (setq pts '() bul '())
      (foreach x d
        (cond ((= (car x) 10) (setq pts (cons (ms-2d (cdr x)) pts) bul (cons 0.0 bul)))
              ((= (car x) 42) (setq bul (cons (cdr x) (cdr bul)))))
      )
      (setq pts (reverse pts) bul (reverse bul))
      (if (= 1 (logand 1 (cdr (assoc 70 d))))
        (setq pts (append pts (list (car pts)))))
      (setq i 0)
      (while (< i (1- (length pts)))
        (setq p1 (nth i pts) p2 (nth (1+ i) pts) c (distance p1 p2) b (nth i bul))
        (if (and b (/= b 0.0))
          (progn (setq th (* 4.0 (atan (abs b))))
                 (setq tot (+ tot (/ (* c th) (* 2.0 (sin (/ th 2.0)))))))
          (setq tot (+ tot c)))
        (setq i (1+ i))
      )
      tot
    ))
  )
)
;; an arc's sweep from start angle a1 anticlockwise to a2, 0 to 2 pi
(defun ms-arc-sweep (a1 a2 / s)
  (setq s (rem (- a2 a1) (* 2 pi)))
  (if (< s 0) (setq s (+ s (* 2 pi))))
  (if (<= s 1e-12) (+ s (* 2 pi)) s))

(defun ms-start-point (e / d)
  (setq d (entget e))
  (if (= (cdr (assoc 0 d)) "ARC")
    (ms-2d (polar (cdr (assoc 10 d)) (cdr (assoc 50 d)) (cdr (assoc 40 d))))
    (car (ms-pline-pts e))))
(defun ms-end-point (e / d)
  (setq d (entget e))
  (if (= (cdr (assoc 0 d)) "ARC")
    (ms-2d (polar (cdr (assoc 10 d)) (cdr (assoc 51 d)) (cdr (assoc 40 d))))
    (last (ms-pline-pts e))))

;; Set the length of a line, arc or open polyline to len by moving the end
;; nearest pt (CADCraft's LENGTHEN will not change a polyline whose end
;; segment is an arc). A polyline is trimmed back through its vertices, or its
;; end segment carried on: straight on, or round its arc.
(defun ms-set-length (e len pt / d typ atend del r)
  (setq d (entget e) typ (cdr (assoc 0 d))
        atend (< (distance (ms-2d pt) (ms-end-point e)) (distance (ms-2d pt) (ms-start-point e)))
        del (- len (ms-curve-length e)))
  (cond
    ((= typ "LINE")
     (if atend
       (entmod (subst (cons 11 (polar (cdr (assoc 10 d)) (angle (cdr (assoc 10 d)) (cdr (assoc 11 d))) len))
                      (assoc 11 d) d))
       (entmod (subst (cons 10 (polar (cdr (assoc 11 d)) (angle (cdr (assoc 11 d)) (cdr (assoc 10 d))) len))
                      (assoc 10 d) d))))
    ((= typ "ARC")
     (setq r (cdr (assoc 40 d)))
     (if (>= (/ len r) (- (* 2 pi) 1e-6))
       (princ "\nThe arc would close on itself: not lengthened.")
       (if atend
         (entmod (subst (cons 51 (+ (cdr (assoc 50 d)) (/ len r))) (assoc 51 d) d))
         (entmod (subst (cons 50 (- (cdr (assoc 51 d)) (/ len r))) (assoc 50 d) d)))))
    ((= typ "LWPOLYLINE") (ms-pl-set-end e del atend)))
  (entupd e))

;; a polyline's vertices as (point bulge start-width end-width), and back
(defun ms-pl-verts (d / out v)
  (foreach x d
    (cond ((= (car x) 10) (if v (setq out (cons v out))) (setq v (list (ms-2d (cdr x)) 0.0 nil nil)))
          ((and v (= (car x) 42)) (setq v (list (car v) (cdr x) (caddr v) (cadddr v))))
          ((and v (= (car x) 40)) (setq v (list (car v) (cadr v) (cdr x) (cadddr v))))
          ((and v (= (car x) 41)) (setq v (list (car v) (cadr v) (caddr v) (cdr x))))))
  (if v (setq out (cons v out)))
  (reverse out))
;; the polyline e (entget d) with its vertices replaced by vs
(defun ms-pl-put (e d vs / head)
  (foreach x d
    (if (and (not (member (car x) '(10 40 41 42 91))) (not (assoc 10 (list x))))
      (setq head (cons x head))))
  (setq head (reverse head))
  (setq head (subst (cons 90 (length vs)) (assoc 90 head) head))
  (entmod (append head
                  (apply 'append
                         (mapcar '(lambda (v) (append (list (cons 10 (car v)))
                                                      (if (caddr v) (list (cons 40 (caddr v))))
                                                      (if (cadddr v) (list (cons 41 (cadddr v))))
                                                      (list (cons 42 (cadr v)))))
                                 vs)))))
;; the vertices the other way round: each bulge moves to the vertex before and
;; changes sign, and the widths swap
(defun ms-pl-reverse (vs / pts)
  (setq pts (reverse vs))
  (mapcar '(lambda (v n) (list (car v) (- (cadr n)) (cadddr n) (caddr n)))
          pts (append (cdr pts) (list (list nil 0.0 nil nil)))))
;; the length of a segment from p1 (bulge b) to p2
(defun ms-seg-len (p1 p2 b / c th)
  (setq c (distance p1 p2))
  (if (< (abs b) 1e-9) c
    (progn (setq th (* 4.0 (abs (atan b)))) (/ (* c th) (* 2.0 (sin (/ th 2.0))))))))
;; the radius of that segment's arc
(defun ms-seg-rad (p1 p2 b) (/ (distance p1 p2) (* 2.0 (sin (* 2.0 (abs (atan b)))))))
;; the point at distance l along that segment from p1 (straight on past p2, or
;; round its arc), and the bulge from p1 to it
(defun ms-seg-at (p1 p2 b l / th r cen sl)
  (if (< (abs b) 1e-9)
    (list (polar p1 (angle p1 p2) l) 0.0)
    (progn
      (setq th (* 4.0 (atan b)) r (ms-seg-rad p1 p2 b)
            cen (polar p1 (- (+ (angle p1 p2) (if (> th 0) (/ pi 2) (/ pi -2))) (/ th 2.0)) r)
            sl (* (/ l r) (if (> th 0) 1.0 -1.0)))
      (list (ms-2d (polar cen (+ (angle cen p1) sl) r)) (/ (sin (/ sl 4.0)) (cos (/ sl 4.0)))))))
;; move a polyline's end (atend, else its start) del along it: back (del < 0)
;; through its vertices, or on (del > 0) along its end segment
(defun ms-pl-set-end (e del atend / d vs n p1 pe b l q)
  (setq d (entget e) vs (ms-pl-verts d))
  (if (not atend) (setq vs (ms-pl-reverse vs)))
  ;; whole end segments trimmed off
  (while (and (< del 0) (> (length vs) 2)
              (<= (setq l (ms-seg-len (car (nth (- (length vs) 2) vs)) (car (last vs))
                                      (cadr (nth (- (length vs) 2) vs))))
                  (- del)))
    (setq del (+ del l) vs (reverse (cdr (reverse vs)))))
  (setq n (length vs) p1 (nth (- n 2) vs) pe (last vs) b (cadr p1)
        l (ms-seg-len (car p1) (car pe) b))
  (if (and (> (abs b) 1e-9) (>= (/ (+ l del) (ms-seg-rad (car p1) (car pe) b)) (- (* 2 pi) 1e-6)))
    (princ "\nThe end arc would close on itself: not lengthened.")
    (progn
      (setq q (ms-seg-at (car p1) (car pe) b (max 0.0 (+ l del))))
      (setq vs (append (reverse (cddr (reverse vs)))
                       (list (list (car p1) (cadr q) (caddr p1) (cadddr p1))
                             (list (car q) 0.0 (caddr pe) (cadddr pe)))))
      (if (not atend) (setq vs (ms-pl-reverse vs)))
      (ms-pl-put e d vs))))

;; set PLINEGEN on a lightweight polyline (replaces PEDIT Ltype gen)
(defun ms-plinegen (e / d f)
  (setq d (entget e))
  (if (= (cdr (assoc 0 d)) "LWPOLYLINE")
    (progn
      (setq f (cdr (assoc 70 d)))
      (entmod (subst (cons 70 (logior f 128)) (assoc 70 d) d))
    )
  )
)

;; constant width on a lightweight polyline (replaces PEDIT Width)
(defun ms-pl-width (e w / d)
  (setq d (entget e))
  (if (= (cdr (assoc 0 d)) "LWPOLYLINE")
    (progn
      (setq d (vl-remove-if (function (lambda (x) (member (car x) '(40 41)))) d))
      (if (assoc 43 d)
        (setq d (subst (cons 43 w) (assoc 43 d) d))
        (setq d (append d (list (cons 43 w)))))
      (entmod d)
    )
  )
)

;; straight polyline from a point list
(defun ms-pline (pts w closed)
  (command "_.pline" (car pts) "w" w w)
  (foreach p (cdr pts) (command p))
  (if closed (command "c") (command ""))
  (entlast)
)

;;; --------------------------------------------------------------------------
;;;  Blocks
;;;  Dynamic blocks have one plain block per visibility state in
;;;  CADCraft/Blocks/<category>/<Block>-<State>.dwg
;;; --------------------------------------------------------------------------

(setq *ms-states* '(
  ("Mbox" "T_Ducting" "300 x 300" "450 x 450" "600 x 450" "900 x 900" "300 x 300 Twin Wall" "450 x 450 Twin Wall" "600 x 450 Twin Wall" "900 x 900 Twin Wall")
  ("Mlbx" "T_Ducting" "Hexagonal" "Square")
  ("Mpbx" "T_Ducting" "Retension Socket" "Socket 1" "Socket 2")
  ("Bollard" "T_Furniture" "Keep Right" "Keep Left" "No Entry")
  ("ESP" "T_Furniture" "Top Left" "Bottom Left" "Top Right" "Bottom Right")
  ("Railing" "T_Furniture" "1m" "2m")
  ("Lamp Column" "T_Furniture" "4m Post Top" "5m Post Top" "6m Post Top" "6m Single Arm" "8m Single Arm" "10m Single Arm" "12m Single Arm" "8m Double Arm" "10m Double Arm" "12m Double Arm" "8m Curved Arm" "10m Curved Arm" "5m Heritage" "20m High Mast")
  ("M6arw" "T_Lines" "Ahead" "Left" "Right" "Ahead + Left" "Ahead + Right")
  ("Marw" "T_Lines" "Ahead" "Left" "Right" "Ahead + Left" "Ahead + Right")
  ("Mgw" "T_Lines" "Standard" "Cycle (small)")
  ("M9arw" "T_Lines" "Ahead" "Left" "Right" "Ahead + Left" "Ahead + Right")
  ("Mmerg" "T_Lines" "Merge L (4.5m)" "Merge L (6m)" "Merge L (9m)" "Merge R (4.5m)" "Merge R (6m)" "Merge R (9m)")
  ("Mdea" "T_Lines" "Demarcation (R)" "Demarcation (L)" "Demarcation (R) 16m" "Demarcation (L) 16m" "Demarcation (R) 32m" "Demarcation (L) 32m")
  ("Mturn" "T_Lines" "Left 3m" "Right 3m" "Left 4.5m" "Right 4.5m")
  ("Mcyclearw" "T_Lines" "Ahead 1m" "Left 1m" "Right 1m" "Ahead 2m" "Left 2m" "Right 2m")
  ("Mbike" "T_Lines" "1215" "1215 Reversed" "1780" "1780 Reversed" "2750" "2750 Reversed")
  ("Mslow" "T_Lines" "1600" "2800")
  ("Mspeed" "T_Lines" "10 (4.3m)" "10 (7.5m)" "15 (4.3m)" "15 (7.5m)" "20 (4.3m)" "20 (7.5m)" "30 (4.3m)" "30 (7.5m)" "40 (4.3m)" "40 (7.5m)" "50 (4.3m)" "50 (7.5m)" "60 (4.3m)" "60 (7.5m)" "70 (4.3m)" "70 (7.5m)")
  ("Mbusstop" "T_Lines" "Stop" "Stand")
  ("Mkeepclear" "T_Lines" "1600 with bars" "1600" "2800 with bars" "2800")
  ("Mlook" "T_Lines" "Look right" "Look left")
  ("Mend" "T_Lines" "705" "1035" "1600")
  ("Mcycleslow" "T_Lines" "705" "1035")
  ("Extension Bracket" "T_Signals" "Extension Bracket 1m" "Extension Bracket 750mm" "Extension Bracket 500mm" "Extension Bracket 250mm")
  ("HLouvers" "T_Signals" "H Red" "H Amber" "H Green" "H Red Amber" "H Amber Green" "H Red Green" "H Red Amber Green")
  ("Mast Arm" "T_Signals" "Mast Arm 4m" "Mast Arm 6m" "Mast Arm 8m" "Mast Arm 10m" "Mast Arm 12m" "Mast Arm 4m Rotating" "Mast Arm 6m Rotating" "Mast Arm 8m Rotating" "Mast Arm 10m Rotating" "Mast Arm 12m Rotating")
  ("Mcam" "T_Signals" "MVD1" "MVD2" "MVD3" "MVD4" "Kerb side")
  ("Mcont" "T_Signals" "Generic Controller" "Generic Controller with BT Access" "telent Large 690x450mm" "telent Small 500x450mm" "Siemens Large 715x380mm" "Siemens Small 460x340mm" "Dyniq Large 740x380mm" "Dyniq Small 695x325mm" "Urban 64 Controller")
  ("MiniSigsBoxSignNew" "T_Signals" "TL" "BL" "TL BL" "TR" "TL TR" "BL TR" "TL BL TR" "BR" "TL BR" "BL BR" "TL BL BR" "TR BR" "TL TR BR" "BL TR BR" "TL BL TR BR")
  ("Mnorth" "T_Signals" "100%" "75%" "50%" "25%")
  ("Mpbu" "T_Signals" "Tactile Motor - NO" "Tactile Motor - YES (Left)" "Tactile Motor - YES (Right)")
  ("Mped" "T_Signals" "Far sided Ped" "Far sided Toucan (L)" "Far sided Toucan (R)" "Near Side + PBU" "Near Side (2) + PBU" "Near Side + PBU + Cycle" "Near Side (2) + PBU + Cycle" "Far sided Ped + Countdown (L)" "Far sided Ped + Countdown (R)" "Far sided Equestrian" "Near Side Equestrian" "Near Side Equestrian + PBU")
  ("Mpole" "T_Signals" "Standard Pole" "Crank Pole" "Stub Pole" "Wide Base" "Wide Base + Low Level Access" "Urban 64 Block")
  ("Mpri" "T_Signals" "P- F Green" "P- RTA" "P- LTA" "P- Ahead (L)" "P- Ahead (R)" "P- RTIGA" "P- LT Filter" "P- Cycle" "P- Cycle Filter" "P- Tram" "P- Bus")
  ("Msec" "T_Signals" "S- F Green" "S- RTA" "S- LTA" "S- Ahead (L)" "S- Ahead (R)" "S- RTIGA" "S- LT Filter" "S- Cycle" "S- Cycle Filter" "S- Tram" "S- Bus")
  ("TunnelHood" "T_Signals" "General" "Red" "Amber" "Green" "Red Amber" "Amber Green" "Red Green" "Red Amber Green")
  ("VLouvers" "T_Signals" "V Red" "V Amber" "V Green" "V Red Amber" "V Amber Green" "V Red Green" "V Red Amber Green")
  ("Directional Arrow" "T_TM" "Keep Left" "Keep Right")
  ("Giveway to oncoming vehicles" "T_TM" "GiveWay to Oncoming" "GiveWay to Oncoming + End")
  ("Priority Over Oncoming Vehicles" "T_TM" "Priority Over On Coming Veh" "Priority Over On Coming Veh + End")
  ("Road Narrows Ahead" "T_TM" "Left" "Right" "Left + Single file Traffic" "Right + Single file Traffic")
  ("Road Works Ahead" "T_TM" "Road Works" "Road Works + End")
  ("Temporary Footway Closure" "T_TM" "Temp Footway Closure" "Cyclists Dismount" "Crossing Not In Use")
  ("Mobile Works Lanes Closed" "T_TM" "3 lanes right closed 500 yds" "3 lanes right closed Ahead" "3 lanes right closed no plate" "3 lanes left closed 500 yds" "3 lanes left closed Ahead" "3 lanes left closed no plate" "3 lanes two right closed 500 yds" "3 lanes two right closed Ahead" "3 lanes two right closed no plate" "3 lanes two left closed 500 yds" "3 lanes two left closed Ahead" "3 lanes two left closed no plate" "2 lanes right closed 500 yds" "2 lanes right closed Ahead" "2 lanes right closed no plate" "2 lanes left closed 500 yds" "2 lanes left closed Ahead" "2 lanes left closed no plate")
  ("Mobile Works Keep Right" "T_TM" "Keep right" "Keep left")
  ("Maintenance Vehicle Plate" "T_TM" "Highway" "Motorway" "Road")
  ("Temporary Lane Availability" "T_TM" "Right lane closed" "Right lane closed 200 yds" "Left lane closed" "Left lane closed 200 yds" "Two right lanes closed" "Two right lanes closed 200 yds" "Two left lanes closed" "Two left lanes closed 200 yds" "Contraflow" "Contraflow 200 yds")
  ("Temporary Layout Lane Restrictions" "T_TM" "Use hard shoulder" "Narrow lanes" "No top panel")
  ("Temporary Layout Rejoin" "T_TM" "Rejoin main carriageway" "Narrow lanes" "No top panel")
  ("Temporary No Stopping" "T_TM" "Metropolitan Police" "Police" "No name")
  ("Check Point Lanes" "T_TM" "Get in lane" "Stay in lane")
  ("Changes Ahead" "T_TM" "Signal timings changed" "Signal priorities changed" "New traffic signals" "New road layout" "New roundabout" "New one way system" "New traffic islands" "New zebra crossing" "Changed priorities" "Gap closed")
  ("Steep Hill Downwards" "T_Signs" "10%" "12%" "14%" "15%" "17%" "20%" "25%")
  ("Steep Hill Upwards" "T_Signs" "10%" "12%" "14%" "15%" "17%" "20%" "25%")
  ("Maximum Headroom" "T_Signs" "3.6m (12ft 0in)" "3.8m (12ft 6in)" "3.9m (13ft 0in)" "4.1m (13ft 6in)" "4.2m (14ft 0in)" "4.4m (14ft 6in)" "4.5m (15ft 0in)" "4.7m (15ft 6in)" "4.8m (16ft 0in)" "5.0m (16ft 6in)")
  ("Water Course Alongside Road" "T_Signs" "Water on Left" "Water on Right")
  ("Cycle Crossing" "T_Signs" "Facing Right" "Facing Left")
  ("No Right Turn" "T_Signs" "No Right Turn" "No Left Turn")
  ("No Vehicles" "T_Signs" "No vehicles half mile" "No vehicles" "Play Street" "No plate")
  ("Motor Vehicles Prohibited" "T_Signs" "Standard" "Motorcycle Reversed")
  ("Goods Vehicle Weight Limit" "T_Signs" "7.5t" "3t" "5t" "10t" "13t" "17t" "18t")
  ("Structural Weight Limit" "T_Signs" "18t" "3t" "7.5t" "10t" "13t" "26t" "33t")
  ("Tunnel Dangerous Goods" "T_Signs" "Category B" "Category C" "Category D" "Category E")
  ("Towed Caravans Prohibited" "T_Signs" "Standard" "Reversed")
  ("Solo Motorcycles Prohibited" "T_Signs" "Standard" "Reversed")
  ("Horse Drawn Vehicles Prohibited" "T_Signs" "Standard" "Reversed")
  ("Length Limit" "T_Signs" "9.9m" "32ft 6in" "9.9m Reversed" "32ft 6in Reversed")
  ("Width Limit" "T_Signs" "1.6m (5ft 6in)" "1.8m (6ft 0in)" "2.0m (6ft 6in)" "2.1m (7ft 0in)" "2.2m (7ft 6in)")
  ("Height Limit" "T_Signs" "3.6m (12ft 0in)" "3.8m (12ft 6in)" "3.9m (13ft 0in)" "4.1m (13ft 6in)" "4.2m (14ft 0in)" "4.4m (14ft 6in)" "4.5m (15ft 0in)" "4.7m (15ft 6in)" "4.8m (16ft 0in)" "5.0m (16ft 6in)")
  ("Buses Cycles and Taxis Only" "T_Signs" "Standard" "Local bus")
  ("Buses Cycles and Motorcycles Only" "T_Signs" "Standard" "Local bus")
  ("Buses Cycles Motorcycles and Taxis Only" "T_Signs" "Standard" "Local bus")
  ("Trams and Buses Only" "T_Signs" "Standard" "Local bus")
  ("Trams Buses and Cycles Only" "T_Signs" "Standard" "Local bus")
  ("Trams Buses Cycles and Taxis Only" "T_Signs" "Standard" "Local bus")
  ("Trams Buses Cycles Motorcycles and Taxis Only" "T_Signs" "Standard" "Local bus")
  ("Part Time Signals Plate" "T_Signs" "Part time signals" "Part time signals + arrow left" "Part time signals + arrow right" "Peak hour signals" "Peak hour signals + arrow left" "Peak hour signals + arrow right" "Traffic control" "Traffic control + arrow left" "Traffic control + arrow right")
  ("Speed Limit" "T_Signs" "30" "20" "40" "50" "60" "70" "10" "15" "20 repeater (300mm)" "30 repeater (300mm)" "40 repeater (300mm)" "50 repeater (450mm)")
  ("National Speed Limit" "T_Signs" "Standard" "Repeater (450mm)")
  ("Minimum Speed Limit" "T_Signs" "30" "20" "40" "50")
  ("End of Minimum Speed Limit" "T_Signs" "30" "20" "40" "50")
  ("20 mph Zone Ends" "T_Signs" "30" "40" "50" "60" "National")
  ("Distance Plate" "T_Signs" "2 miles" "1 mile" "half mile" "100 yds" "200 yds" "500 yds")
  ("Exception Plate" "T_Signs" "Except buses" "Except for access" "Except for loading" "Except trams" "Except taxis" "Except cycles" "and authorised vehicles")
  ("Migratory Toad Crossing" "T_Temp" "No plate" "For 1 mile" "For 500 yds")
  ("Flood" "T_Temp" "No plate" "200 yds" "Arrow left" "Arrow right" "200 yds Arrow left" "200 yds Arrow right")
  ("No Smoking" "T_Temp" "No plate" "200 yds" "Arrow left" "Arrow right" "200 yds Arrow left" "200 yds Arrow right")
  ("Ice or Snow" "T_Temp" "No plate" "Ice" "Ice for 2 miles" "Snowdrifts" "Snowdrifts for 2 miles")
  ("Uneven Road" "T_Temp" "No plate" "For 1 mile" "For 500 yds")
  ("Slippery Road" "T_Temp" "No plate" "For 1 mile" "For 500 yds")
  ("Other Danger" "T_Temp" "No plate" "Accident" "Census" "Dust cloud" "Fallen tree" "Frost damage" "Overhead cable repairs" "Runners in road" "Smoke" "Walkers in road" "Accident Arrow left" "Accident Arrow right")
  ("Cycle Race or Test" "T_Temp" "No plate" "Cycle event" "Child cycle tests" "Child cycle training")
  ("Road Works Temporary" "T_Temp" "No plate" "1 mile" "For 1 mile" "Arrow left" "Arrow right" "Line painting" "At level crossing" "Blasting" "Ditching" "Grass cutting" "Gritting" "Gully emptying" "Hedge cutting" "Lighting maintenance" "Mobile road works" "On hard shoulder" "On slip road" "Overhead works" "Road sweeping" "Salting" "Sign erection" "Sign maintenance" "Snow ploughing" "Surveying" "Tree cutting" "Weed spraying" "End")
  ("Loose Chippings" "T_Temp" "No plate" "200 yds" "For 1 mile" "Arrow left" "Arrow right")
  ("Wait Here" "T_Temp" "Red light" "Stop sign" "Red light convoy" "Stop sign convoy" "Green light follow convoy" "Traffic control follow convoy")
  ("Junction Control Wait Here" "T_Temp" "3-way" "4-way")
  ("New Level Crossing Ahead" "T_Temp" "With control" "Without control")
  ("Priority Over Oncoming" "T_Advisory" "Priority over oncoming" "End")
  ("One Way Pedestrians" "T_Advisory" "Left" "Right")
  ("Ramped Access" "T_Advisory" "Ramp down" "Ramp up")
  ("Stepped Access" "T_Advisory" "Steps down" "Steps up")
  ("No Through Road" "T_Advisory" "Standard" "Except cycles")
  ("No Through Road Junction Ahead" "T_Advisory" "Side road left" "Side road right" "T junction left" "T junction right")
  ("Single Track Road" "T_Advisory" "With passing places" "No passing places" "Use passing places")
  ("Tunnel Name" "T_Advisory" "Motorway" "All-purpose road")
  ("Dual Carriageway Ahead" "T_Advisory" "2 miles" "1 mile" "Half mile")
  ("Dual Carriageway For" "T_Advisory" "Half mile" "Quarter mile")
  ("No Hard Shoulder" "T_Advisory" "400 yards ahead" "For 400 yards" "For 400 yds")
  ("Lane Gain" "T_Advisory" "873 Left" "873 Right" "874 Left" "874 Right")
  ("Lane Drop" "T_Advisory" "Left lane ends" "Right lane ends")
  ("Overtaking Lane Ahead" "T_Advisory" "2 miles" "1 mile" "Half mile")
  ("Overtaking Lane For" "T_Advisory" "2 miles" "1 mile")
  ("Overtaking Lane Ends" "T_Advisory" "300 yards" "200 yards" "100 yards")
  ("Overtaking Lane Ends Dual" "T_Advisory" "300 yards" "200 yards" "100 yards")
  ("Countdown Markers" "T_Advisory" "300 yards" "200 yards" "100 yards")
  ("Lane Destination" "T_Advisory" "Ahead and right turn" "Ahead and ahead-right" "Four lanes except buses")
  ("Unsuitable For" "T_Advisory" "heavy goods vehicles" "articulated vehicles" "motor vehicles" "wide vehicles" "long vehicles" "buses" "trailers" "caravans" "HGVs")
  ("Unsuitable For HGVs" "T_Advisory" "Symbol with arrow" "Unsuitable for HGVs" "Unsuitable for heavy goods vehicles")
  ("Police Waiting" "T_Advisory" "Police vehicles only" "Police patrol vehicles only" "Authorised vehicles only")
  ("Bus Lane At Junction" "T_Advisory" "Left" "Right" "Both ways")
  ("Cycle Lane At Junction" "T_Advisory" "Left" "Right")
  ("Contraflow Bus And Cycle Lane" "T_Advisory" "Left" "Right")
  ("Cycle Route Number" "T_Advisory" "National" "Regional")
  ("Look Bus Lane" "T_Advisory" "Look right" "Look both ways" "Look left")
  ("Look Cycle Lane" "T_Advisory" "Look right" "Look both ways" "Look left")
  ("Look Bus And Cycle Lane" "T_Advisory" "Look right" "Look both ways" "Look left")
  ("Look Tramway" "T_Advisory" "Look right" "Look both ways" "Look left")
  ("Cyclists Dismount" "T_Advisory" "Cyclists dismount" "Cyclists rejoin carriageway" "Cyclists rejoin carriageway 3 lines")
  ("Cycle Parking" "T_Advisory" "Side by side" "Stacked")
  ("Taxi Rank Information" "T_Advisory" "Stand for 3 taxis")
  ("Keep Your Distance" "T_Advisory" "Keep your distance" "Check your distance")
  ("Parking Ahead" "T_Advisory" "1 mile" "Half mile" "Quarter mile")
  ("Emergency Telephone Ahead" "T_Advisory" "Parking and SOS" "Parking above SOS" "SOS only")
  ("Traffic Signal Cameras" "T_Advisory" "Portrait" "Landscape")
  ("Hospital Ahead" "T_Advisory" "No A and E" "A and E not 24 hrs" "Minor injury unit not 24 hrs")
  ("Phone Before Crossing" "T_Advisory" "Long low vehicles" "Large or slow vehicles")
  ("Park Here And Use Phone" "T_Advisory" "Park here and use phone" "Phone at crossing")
  ("Telephone Direction" "T_Advisory" "Telephone left" "Telephone right" "SOS left" "SOS right")
  ("Premises Entry And Exit" "T_Advisory" "In" "Out" "No exit" "No entry")
))

;; blocks whose geometry is drawn in millimetres rather than metres
(setq *ms-mm-blocks* '("Temporary Footway Closure"))

(defun ms-block-factor (base)
  (if (member base *ms-mm-blocks*) (/ (ms-scale) 1000.0) (ms-scale))
)

;; size settings (%) for some blocks: ped symbols, and the staging arrows and symbols
;; signs have one for each kind of sign. Cones and barriers stay at their real size.
(defun ms-pct (key / v) (if (> (setq v (ms-num key 100.0)) 0) (/ v 100.0) 1.0))
(defun ms-size-setting (cat base)
  (cond ((or (= cat "T_Temp") (= base "New Signals Ahead")) (ms-pct "TempSignsScale"))
        ((or (= cat "T_Signs") (member base '("Warning Sign" "Signals Ahead"))) (ms-pct "SignsScale"))
        ((= cat "T_Advisory") (ms-pct "AdvisorySignsScale"))
        ((and (= cat "T_TM") (not (member base '("Cone" "Traffic Barrier")))) (ms-pct "TMSignsScale"))
        ((= base "Mped") (/ (ms-num "PedestrianScale" 100.0) 100.0))
        ((member base '("GA0" "GA1" "GA2" "GA3" "GA4" "GA5" "GA6" "STP1" "STP2"))
         (/ (ms-num "StageArrowScale" 100.0) 100.0))
        (T 1.0)))

(defun ms-states (base) (cddr (assoc base *ms-states*)))

;; ask for a visibility state (or take the one the ribbon chose)
(defun ms-state (base / states def n i ans)
  (setq states (ms-states base))
  (cond
    ((null states) nil)
    ((and (assoc base *MS-NEXT-STATES*) (member (cdr (assoc base *MS-NEXT-STATES*)) states))
     (setq ans (cdr (assoc base *MS-NEXT-STATES*)))
     (setq *MS-NEXT-STATES* (vl-remove-if (function (lambda (x) (= (car x) base))) *MS-NEXT-STATES*))
     (setq *ms-last-state* (cons (cons base ans) *ms-last-state*))
     ans)
    ((and *MS-NEXT-STATE* (member *MS-NEXT-STATE* states))
     (setq ans *MS-NEXT-STATE* *MS-NEXT-STATE* nil)
     (setq *ms-last-state* (cons (cons base ans) *ms-last-state*))
     ans)
    ((= (length states) 1) (car states))
    (T
     (setq *MS-NEXT-STATE* nil)
     (setq def (cdr (assoc base *ms-last-state*)))
     (if (not (member def states)) (setq def (car states)))
     (setq n (length states) i 0)
     (prompt (strcat "\n" base " types:"))
     (foreach s states
       (setq i (1+ i))
       (prompt (strcat "\n  " (itoa i) ". " s)))
     (setq i (1+ (- n (length (member def states)))))
     (initget 6)
     (setq ans (getint (strcat "\nSelect type [1-" (itoa n) "] <" (itoa i) ">: ")))
     (if (or (null ans) (> ans n)) (setq ans i))
     (setq ans (nth (1- ans) states))
     (setq *ms-last-state* (cons (cons base ans) *ms-last-state*))
     ans)
  )
)

;; block name if defined, otherwise the file to define it from
(defun ms-blockref (cat base state / name)
  (setq name (if state (strcat base "-" state) base))
  (cond ((tblsearch "BLOCK" name) name)
        ((= cat "Generated") (ms-path (strcat "CADCraft/Blocks/Generated/" base ".dwg")))
        (T (ms-path (strcat "CADCraft/Blocks/" cat "/" name ".dwg"))))
)

;; The block file for cat/base/state, even when the drawing has the block
(defun ms-blockfile (cat base state / name)
  (setq name (if state (strcat base "-" state) base))
  (cond ((= cat "Generated") (ms-path (strcat "CADCraft/Blocks/Generated/" base ".dwg")))
        (T (ms-path (strcat "CADCraft/Blocks/" cat "/" name ".dwg"))))
)

;; If the drawing already has this block, reload its definition from the file
;; and move the attributes of the copies already placed to match, so an
;; updated block file reaches drawings made before the update.
(defun ms-refresh-block (cat base state / name)
  (setq name (if state (strcat base "-" state) base))
  (if (tblsearch "BLOCK" name)
    (progn
      (setvar "attreq" 0)
      (command "-insert" (strcat name "=" (ms-blockfile cat base state)) (list 0 0) 1 1 0)
      (entdel (entlast))
      (command "_.attsync" "_N" name)
      (setvar "attreq" oldattreq)))
)

;; Interactive insert: pick the point (snap = T for centre snap),
;; rot = nil asks for the rotation, otherwise degrees
(defun ms-insert (cat base snap rot / st blk f)
  (setq st (ms-state base)
        blk (ms-blockref cat base st)
        f (* (ms-block-factor base) (ms-size-setting cat base)))
  (setvar "attreq" 0)
  (ms-abs-angles)
  (if snap (setvar "osmode" 4))
  (prompt (strcat "\nInsert " (if st (strcat base " - " st) base) ": "))
  (command "-insert" blk pause)
  (if snap (setvar "osmode" oldsnap))
  (if rot
    (command f f rot)
    (progn (command f f 0) (ms-rotate-north (entlast))))
  (setvar "attreq" oldattreq)
  (entlast)
)

;; Turn a block that is drawn facing north so that its north follows the
;; cursor, starting from north. CADCraft measures a picked rotation from east
;; whatever ANGBASE says, so the block goes in at 0 and is turned with Rotate,
;; Reference = north. Typed angles count from north, anticlockwise.
(defun ms-rotate-north (e / ab ad d)
  (setq ab (getvar "angbase") ad (getvar "angdir") d (entget e))
  (setvar "angbase" (/ pi 2)) (setvar "angdir" 0)
  (prompt "\nRotation angle (from north): ")
  ;; reference = where the block's north points now (its rotation, from north)
  (command "_.rotate" e "" (cdr (assoc 10 d)) "_R" (ms-deg (cdr (assoc 50 d))) pause)
  (setvar "angbase" ab) (setvar "angdir" ad)
  e
)

;; Rotate a placed block about its insertion point with the mouse, the same
;; way as when it is inserted: its north follows the cursor.
(defun c:MRotBlk (/ es d)
  (oldstuff)
  (setq es (entsel "\nSelect the block to rotate: "))
  (if (and es (= (cdr (assoc 0 (setq d (entget (car es))))) "INSERT"))
    (ms-rotate-north (car es))
    (princ "\nNot a block!"))
  (oldback)
)

;; Non-interactive insert at a point with optional attribute values
(defun ms-insert-at (cat base state pt sc rotdeg attvals / blk ab ad)
  (setq blk (ms-blockref cat base state) ab (getvar "angbase") ad (getvar "angdir"))
  (ms-abs-angles)
  (if attvals
    (progn (setvar "attreq" 1)
           (command "-insert" blk pt sc sc rotdeg)
           (foreach v attvals (command v)))
    (progn (setvar "attreq" 0)
           (command "-insert" blk pt sc sc rotdeg)))
  (setvar "angbase" ab) (setvar "angdir" ad)
  (entlast)
)

;; set attribute values on a block reference by tag
(defun ms-set-attribs (ins tagvals / e d tv)
  (setq e (entnext ins))
  (while (and e (= (cdr (assoc 0 (setq d (entget e)))) "ATTRIB"))
    (if (setq tv (assoc (strcase (cdr (assoc 2 d))) tagvals))
      (entmod (subst (cons 1 (cdr tv)) (assoc 1 d) d)))
    (setq e (entnext e))
  )
  (entupd ins)
)

;;; --------------------------------------------------------------------------
;;;  Snap settings (saved to CADCraft/osnapN.txt instead of the registry)
;;; --------------------------------------------------------------------------

(defun ms-oss-save (n / f)
  (if (setq f (open (ms-path (strcat "CADCraft/osnap" n ".txt")) "w"))
    (progn (write-line (itoa (getvar "osmode")) f) (close f)
           (princ (strcat "\nCurrent Snap setting saved to position " n)))
    (princ "\nCould not save the snap setting"))
  (princ)
)

(defun ms-oss-load (n / f v)
  (if (and (setq f (open (ms-path (strcat "CADCraft/osnap" n ".txt")) "r")))
    (progn (setq v (read-line f)) (close f)
           (setvar "osmode" (atoi v))
           (princ (strcat "\nCurrent Snap retrieved from position " n)))
    (princ (strcat "\nNo snap setting saved in position " n)))
  (princ)
)

(defun c:Moss1 () (ms-oss-save "1"))
(defun c:Moss2 () (ms-oss-save "2"))
(defun c:Moss3 () (ms-oss-save "3"))
(defun c:Moss1r () (ms-oss-load "1"))
(defun c:Moss2r () (ms-oss-load "2"))
(defun c:Moss3r () (ms-oss-load "3"))

;;; --------------------------------------------------------------------------
;;;  Other stuff
;;; --------------------------------------------------------------------------

(defun c:Mrst (/ a)
  (initget "Yes No")
  (setq a (getkword "\nReset drawing settings? [Yes/No] <N>: "))
  (if (= a "Yes")
    (progn
      (setvar "angdir" 1)
      (setvar "angbase" (degrad 270))
      (setvar "ltscale" 1.0)
      (setvar "psltscale" 1)
      (princ "\nDrawing settings reset.")))
  (princ)
)

;; ---- drawing template: a layout with a frame and a 1:500 viewport ----
;; The frames are Frames/MS Frame <size>.dwg (made by Tools/make_frames.py,
;; and edited from the ribbon's Drawing Template window). Each new layout takes
;; the frame from that file, so edits there reach the drawing's frames too.
;; Millimetres, corner at 0,0, a 10 mm border, and the same size of title block
;; in the bottom right corner of every sheet: 277 x 28.8 on landscape sheets (the
;; A4 strip), 190 x 57.6 on portrait ones. The viewport fills the border round it.
;; (key paper width height portrait file-suffix)
(setq *ms-sheets* '(("A4" "A4" 297.0 210.0 nil "") ("A3" "A3" 420.0 297.0 nil "") ("A2" "A2" 594.0 420.0 nil "")
                    ("A1" "A1" 841.0 594.0 nil "") ("A0" "A0" 1189.0 841.0 nil "")
                    ("A4P" "A4" 210.0 297.0 T " Portrait") ("A3P" "A3" 297.0 420.0 T " Portrait")
                    ("A2P" "A2" 420.0 594.0 T " Portrait") ("A1P" "A1" 594.0 841.0 T " Portrait")
                    ("A0P" "A0" 841.0 1189.0 T " Portrait"))
      *ms-frame-border* 10.0
      *ms-titleblock* '((nil 277.0 28.8) (T 190.0 57.6))    ; (portrait width height)
      *ms-layout-scale* 500.0)       ; 1:500

(defun ms-layout-names (/ d out)
  (foreach p (dictsearch (namedobjdict) "ACAD_LAYOUT")
    (if (= (car p) 3) (setq out (cons (strcase (cdr p)) out))))
  out)

;; From the ribbon: *MS-LAYOUT-SIZE* ("A3") and *MS-LAYOUT-ATTS*, the title
;; block entries as (("PROJECT" . "...") ...). Typed, it asks the size.
(defun c:MSLayout (/ size sh paper port name base n file blk w h m tb bx ys ctr fac lines atts)
  (oldstuff)
  (setq size *MS-LAYOUT-SIZE* atts *MS-LAYOUT-ATTS* *MS-LAYOUT-SIZE* nil *MS-LAYOUT-ATTS* nil)
  (if (not (assoc size *ms-sheets*))
    (progn (initget "A4 A3 A2 A1 A0 A4P A3P A2P A1P A0P")
           (setq size (getkword "\nDrawing size, P for portrait [A4/A3/A2/A1/A0/A4P/A3P/A2P/A1P/A0P] <A3>: "))))
  (if (null size) (setq size "A3"))
  (setq sh (assoc size *ms-sheets*)
        paper (nth 1 sh) w (nth 2 sh) h (nth 3 sh) port (nth 4 sh) m *ms-frame-border*
        tb (cdr (assoc port *ms-titleblock*))
        bx (- w m (car tb)) ys (+ m (cadr tb))        ; left and top edges of the title block
        blk (strcat "MS Frame " paper (nth 5 sh))
        file (ms-path (strcat "Frames/" blk ".dwg")))
  (cond
    ((and (not (tblsearch "BLOCK" blk)) (not (findfile file)))
     (princ (strcat "\nThe drawing frame " file " is missing.")))
    (T
     ;; a free name: MS-Layout A3, then MS-Layout A3 (2) ...
     (setq base (strcat "MS-Layout " paper (nth 5 sh)) name base n 1)
     (while (member (strcase name) (ms-layout-names))
       (setq n (1+ n) name (strcat base " (" (itoa n) ")")))
     ;; what the viewport looks at: the model view on screen, else the model extents
     (setq ctr (if (= (getvar "tilemode") 1)
                 (getvar "viewctr")
                 (mapcar '(lambda (a b) (/ (+ a b) 2.0)) (getvar "extmin") (getvar "extmax"))))
     (setq fac (/ 1000.0 (* *ms-layout-scale* (ms-scale))))   ; paper mm per drawing unit
     ;; 1: the layout, sized to the sheet
     (ms-run-script
       (list (strcat "layout.new {\"name\":" (ms-json name) ",\"viewport\":false}")
             (strcat "layout.set {\"name\":" (ms-json name) "}")
             (strcat "pagesetup {\"layout\":" (ms-json name) ",\"paper\":" (ms-json paper)
                     ",\"landscape\":" (if port "false" "true") ",\"paperUnits\":\"mm\"}")))
     ;; 2: the frame on its layer (FrameLayer setting), from the Frames folder (the drawing's own copy if the file is gone)
     (ms-layer (ms-getd "FrameLayer" "MS_Frame") (ms-colour "FrameColour" 7))
     (ms-run-script
       (list (strcat "insert {\"name\":" (ms-json blk)
                     (if (findfile file) (strcat ",\"file\":" (ms-json file)) "")
                     ",\"at\":[0,0],\"attribs\":{\"SCALE\":"
                     (ms-json (strcat "1:" (rtos *ms-layout-scale* 2 0))) ",\"SIZE\":" (ms-json paper)
                     (if *ms-today* (strcat ",\"DATE\":" (ms-json *ms-today*)) "")
                     (apply 'strcat (mapcar '(lambda (a) (strcat "," (ms-json (car a)) ":" (ms-json (cdr a))))
                                            atts))
                     "}}")))
     ;; 3: the viewport on MS_Viewport, the border round the title block, at 1:500:
     ;; L-shaped where the title block is narrower than the sheet
     (ms-layer "MS_Viewport" 8)
     (ms-run-script
       (list (if (> bx (+ m 0.01))
               (strcat "mview.polygonal {\"points\":["
                       (ms-tab-join (mapcar '(lambda (p) (strcat "[" (ms-jnum (car p)) "," (ms-jnum (cadr p)) "]"))
                                            (list (list m m) (list bx m) (list bx ys) (list (- w m) ys)
                                                  (list (- w m) (- h m)) (list m (- h m))))
                                    ",")
                       "]}")
               (strcat "mview {\"p1\":[" (ms-jnum m) "," (ms-jnum ys) "],\"p2\":["
                       (ms-jnum (- w m)) "," (ms-jnum (- h m)) "]}"))
             "mspace"
             (strcat "zoom {\"mode\":\"center\",\"center\":[" (ms-jnum (car ctr)) "," (ms-jnum (cadr ctr))
                     "],\"factor\":" (rtos fac 2 8) ",\"xp\":true}")
             "pspace"
             "zoom {\"mode\":\"extents\"}"))
     (ms-layer (ms-getd "FrameLayer" "MS_Frame") (ms-colour "FrameColour" 7))
     (princ (strcat "\nLayout \"" name "\" made: " paper (if port " portrait" "") " frame, viewport at 1:"
                    (rtos *ms-layout-scale* 2 0) "."))))
  (oldback)
  (princ)
)
(defun c:OPN () (c:MSLayout))          ; the old command name
(defun c:MSTitleBlock ()
  (princ "\nUse the Edit Title Block button on the Mini Signals ribbon, with the layout tab open.")
  (princ))

;; Draw order: everything on the ducting layer to the back, then the signal
;; blocks (blocks on the signals layer, and the combined MS- blocks) to the front.
;; Model space only.
;; CADCraft's ssget doesn't filter on the layout (group 410): drop the rest here
(defun ms-ss-model (ss / i e)
  (if ss
    (progn (setq i (1- (sslength ss)))
      (while (>= i 0)
        (setq e (ssname ss i) i (1- i))
        (if (/= (strcase (cdr (assoc 410 (entget e)))) "MODEL") (ssdel e ss)))
      (if (> (sslength ss) 0) ss))))
(defun c:MSDrawOrder (/ ducts sigs n)
  (setq ducts (ms-ss-model (ssget "_X" (list (cons 8 (ReturnDuctLayer)))))
        sigs (ms-ss-model (ssget "_X" (list (cons 0 "INSERT")
                               (cons -4 "<OR") (cons 8 (ms-sig-layers)) (cons 2 "MS-*") (cons -4 "OR>")))))
  (if ducts (command "_.draworder" ducts "" "_B"))
  (if sigs (command "_.draworder" sigs "" "_F"))
  (princ (strcat "\nDraw order: " (itoa (if sigs (sslength sigs) 0)) " signal blocks to the front, "
                 (itoa (if ducts (sslength ducts) 0)) " ducting objects to the back."))
  (princ)
)

;; Turns the Traffic Model's own layers off, or back on if they are all off. One undo step.
(defun c:MSModelLayers (/ l n own on others)
  (setq own 0 on 0 others 0 l (tblnext "LAYER" T))
  (while l
    (setq n (strcase (cdr (assoc 2 l))))
    (if (wcmatch n "MS_MODEL_*")
      (progn (setq own (1+ own)) (if (>= (cdr (assoc 62 l)) 0) (setq on (1+ on))))
      (if (>= (cdr (assoc 62 l)) 0) (setq others (1+ others))))
    (setq l (tblnext "LAYER")))
  (cond
    ((= own 0) (princ "\nThere is no traffic model on this drawing."))
    ((= on 0) (command "_.-LAYER" "_On" "MS_Model_*" "")
              (princ "\nThe traffic model is showing."))
    ((= others 0) (princ "\nEvery other layer is off, so nothing would be left to see. Press Model Only in the Traffic Model first."))
    (T (if (wcmatch (strcase (getvar "clayer")) "MS_MODEL_*")
         (command "_.-LAYER" "_Off" "MS_Model_*" "_Y" "")
         (command "_.-LAYER" "_Off" "MS_Model_*" ""))
       (princ "\nThe traffic model is hidden. Press the button again to show it.")))
  (princ)
)

;; says where the user manual is; User Manual in the ribbon's menu opens it
(defun c:MSManual ()
  (princ (strcat "\nThe user manual is " *MS-ROOT* "User Manual/Mini Signals User Manual.pdf"
                 "\nTo open it, choose User Manual in the ribbon's menu."))
  (princ)
)

(defun c:MSInformation ()
  (princ (strcat "\nMini Signals " *MS-VERSION* " by Deakin Enterprises"
                 "\nTested with CADCraft 0.22.1"))
  (princ)
)

(defun c:MiniSigSettings ()
  (princ (strcat "\nMini Signals settings are kept in " (ms-xml-file)
                 "\nOpen the Settings button on the Mini Signals ribbon to change them."))
  (princ)
)

;;; ==========================================================================
;;;  Signals
;;; ==========================================================================

(defun T_Signals ()
  (setq Signals_Layer (ReturnSignalLayer))
  (setq Signals_Colour (ReturnSignalColour))
  (ms-layer Signals_Layer Signals_Colour)
)

(defun c:Mcol ()
  (oldstuff)
  (T_Signals)
  (command "-layer" "color" pause Signals_Layer "")
  (oldback)
)

(defun c:Mpri () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Mpri" T nil) (oldback))
(defun c:Msec () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Msec" T nil) (oldback))
(defun c:Mpole () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Mpole" nil nil) (oldback))
(defun c:Mped () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Mped" T nil) (oldback))
(defun c:Mpbu () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Mpbu" T nil) (oldback))
(defun c:Mcont () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Mcont" nil nil) (oldback))
(defun c:Mcam () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Mcam" T nil) (oldback))
(defun c:Msc () (oldstuff) (T_Signals) (ms-insert "T_Signals" "Msc" T nil) (oldback))
(defun c:Mnorth () (oldstuff) (T_Signals) (ms-insert "T_Signals" "Mnorth" nil nil) (oldback))
(defun c:Mbracket () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Extension Bracket" T nil) (oldback))
(defun c:MstArm () (oldstuff) (T_Signals) (ms-insert "T_Signals" "Mast Arm" nil nil) (oldback))

;; ---- Urban 64: temporary signals on concrete blocks, joined by overhead cables ----
;; A block with its pole is a kind of Mpole and the controller a kind of Mcont,
;; so heads, pole numbers and schedules treat them as any other. A cable is one
;; LINE from pole to pole on its type's layer, power on one side of the poles and
;; data on the other. The 3D drive hangs it between the tops of the poles, and
;; takes the controller's down its pole and along the ground.
(defun c:U64Pole () (setq *MS-U64* T *MS-NEXT-STATES* '(("Mpole" . "Urban 64 Block"))) (c:Mpole))
(defun c:U64Cont () (setq *MS-U64* T *MS-NEXT-STATES* '(("Mcont" . "Urban 64 Controller"))) (c:Mcont))
(defun c:U64Pri () (setq *MS-U64* T *MS-NEXT-STATES* '(("Mpole" . "Urban 64 Block"))) (ms-pole-head "Mpri"))
(defun c:U64Sec () (setq *MS-U64* T *MS-NEXT-STATES* '(("Mpole" . "Urban 64 Block"))) (ms-pole-head "Msec"))

;; What is placed from the Urban 64 tab goes on layers of its own, grouped as those
;; of the Signals tab are: one for all the signal equipment, and one each for phase
;; letters, pole numbers and visibility, with one for each kind of cable. Settings
;; has their names. The tab's buttons run the commands below, which are those of
;; the Signals tab with *MS-U64* set; it is cleared when the command ends.
(defun ms-u64-layer (k) (ms-getd (strcat "Urban64" k "Layer") (strcat "MS_Urban64_" k)))
(defun ms-u64-set (k) (ms-layer (ms-u64-layer k) (ms-colour (strcat "Urban64" k "Colour") (cond ((= k "Power") 30) ((= k "Data") 150) (T 6)))))
;; the layer for signal equipment made current: the Urban 64 one on its tab, or the signals layer
(defun ms-sig () (if *MS-U64* (ms-u64-set "Signals") (T_Signals)))
;; both layers signal equipment can be on, for ssget
(defun ms-sig-layers () (strcat (ReturnSignalLayer) "," (ms-u64-layer "Signals")))
(foreach c '("Mpri" "Msec" "MHighLevel" "Mped" "Mllcs" "VLouver" "HLouver" "BoxSign" "Mpbu" "Mcam" "Mbracket" "MSPoleNumber" "MSPhaseletter" "MSVisibility")
  (eval (read (strcat "(defun c:U64" c " () (setq *MS-U64* T) (c:" c "))"))))
(defun ms-u64-line (k a b / e lt)
  (setq lt (strcat "Overhead_" k))
  (ms-u64-set k)
  (ms-load-ltype lt)
  (command "_.line" (ms-2d a) (ms-2d b) "")
  (setq e (entlast))
  (command "_.chprop" e "" "_LT" lt "_LW" "0.50" "_S" (if (and L_Scale (> L_Scale 0)) (ms-scale) 1.0) "")
  e)
;; the poles: ((name point) ...), the controllers first
(defun ms-u64-poles (/ c p)
  (foreach b (ms-inv-all)
    (cond ((wcmatch (strcase (car b)) "MCONT-URBAN 64*") (setq c (cons (list "Controller" (ms-2d (cadr b))) c)))
          ((wcmatch (strcase (car b)) "MPOLE-URBAN 64*") (setq p (cons (list "Pole" (ms-2d (cadr b))) p)))))
  (append (reverse c) (reverse p)))
;; the cables of a type: ((entity pole pole) ...), a pole nil at a loose end
(defun ms-u64-cables (k poles / ss i d out)
  (if (setq ss (ms-ss-model (ssget "_X" (list '(0 . "LINE") (cons 8 (ms-u64-layer k))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i))
              out (cons (list (ssname ss i) (ms-nearest (ms-2d (cdr (assoc 10 d))) poles (* 0.5 (ms-scale)))
                              (ms-nearest (ms-2d (cdr (assoc 11 d))) poles (* 0.5 (ms-scale)))) out)
              i (1+ i)))))
  out)
(defun ms-u64-joined (a b cables)
  (vl-some '(lambda (c) (or (and (equal (cadr c) a) (equal (caddr c) b)) (and (equal (cadr c) b) (equal (caddr c) a)))) cables))
;; hang a cable between two poles, unless there is one: T if it was drawn
(defun ms-u64-hang (k a b cables / p q g o)
  (if (not (ms-u64-joined a b cables))
    (progn
      (setq p (cadr a) q (cadr b))
      (if (or (> (car p) (+ (car q) 1e-6)) (and (equal (car p) (car q) 1e-6) (> (cadr p) (cadr q))))
        (setq g p p q q g))                               ; always drawn the same way, so the types keep to their sides
      (setq g (+ (angle p q) (* (if (= k "Power") 0.5 -0.5) pi)) o (* 0.12 (ms-scale)))
      (ms-u64-line k (polar p g o) (polar q g o))
      T)))

;; pick the poles one after another
(defun ms-u64-link (kinds / poles a b p n lbl)
  (oldstuff)
  (setq poles (ms-u64-poles) n 0 lbl (if (cdr kinds) "power and data cables" (strcat (strcase (car kinds) T) " cable")))
  (if (< (length poles) 2)
    (princ "\nThere are not two Urban 64 poles on the drawing to join.")
    (progn
      (setvar "osmode" 0)
      (while (setq p (if a (getpoint (cadr a) (strcat "\nNext pole for the " lbl " <Enter to finish>: "))
                         (getpoint (strcat "\nFirst pole or controller for the " lbl ": "))))
        (setq b (ms-nearest (ms-2d p) poles (* 3.0 (ms-scale))))
        (cond ((null b) (princ "\nNo Urban 64 pole or controller there."))
              ((null a) (setq a b))
              ((equal a b) (princ "\nThat is the same pole."))
              (T (foreach k kinds
                   (if (ms-u64-hang k a b (ms-u64-cables k poles)) (setq n (1+ n))
                     (princ (strcat "\nThose two already have a " (strcase k T) " cable."))))
                 (setq a b))))
      (princ (strcat "\n" (itoa n) " cable(s) drawn."))))
  (oldback))
(defun c:U64Power () (ms-u64-link '("Power")))
(defun c:U64Data () (ms-u64-link '("Data")))
(defun c:U64Link () (ms-u64-link '("Power" "Data")))

;; everything joined to a pole by the cables, with the pole
(defun ms-u64-reached (a cables / todo done x)
  (setq todo (list a))
  (while todo
    (setq x (car todo) todo (cdr todo))
    (if (not (member x done))
      (progn
        (setq done (cons x done))
        (foreach c cables
          (cond ((equal (cadr c) x) (if (caddr c) (setq todo (cons (caddr c) todo))))
                ((equal (caddr c) x) (if (cadr c) (setq todo (cons (cadr c) todo)))))))))
  done)
;; join every pole to the controller, by the shortest cables that will do it.
;; Cables already there are kept, but for those left behind by a moved pole.
(defun c:U64LinkAll (/ far poles cables in out best d n gone tot ctl)
  (oldstuff)
  (setq poles (ms-u64-poles) n 0 gone 0 tot 0.0 ctl (and poles (= (car (car poles)) "Controller")))
  (if (< (length poles) 2)
    (princ "\nThere are not two Urban 64 poles on the drawing to join.")
    (progn
      (setvar "osmode" 0)
      (foreach k '("Power" "Data")
        (setq cables nil)
        (foreach c (ms-u64-cables k poles)
          (if (and (cadr c) (caddr c) (not (equal (cadr c) (caddr c)))) (setq cables (cons c cables))
            (progn (entdel (car c)) (setq gone (1+ gone)))))
        (setq best nil)                                   ; the controller to the pole nearest to it
        (if (and ctl (not (cdr (ms-u64-reached (car poles) cables))))
          (progn
            (foreach b poles
              (if (= (car b) "Pole")
                (progn (setq d (distance (cadr (car poles)) (cadr b)))
                       (if (or (null best) (< d (car best))) (setq best (list d (car poles) b))))))
            (if best
              (progn (ms-u64-hang k (cadr best) (caddr best) nil)
                     (setq n (1+ n) tot (+ tot (car best)) far (car best)
                           cables (cons (list nil (cadr best) (caddr best)) cables))))))
        (setq in (ms-u64-reached (car poles) cables) out (vl-remove-if '(lambda (x) (member x in)) poles))
        (while out
          (setq best nil)
          (foreach a (if (cdr in) (vl-remove-if '(lambda (x) (= (car x) "Controller")) in) in) (foreach b out
            (setq d (distance (cadr a) (cadr b)))
            (if (or (null best) (< d (car best))) (setq best (list d a b)))))
          (ms-u64-hang k (cadr best) (caddr best) nil)
          (setq n (1+ n) tot (+ tot (car best)) in (append (ms-u64-reached (caddr best) cables) in)
                out (vl-remove-if '(lambda (x) (member x in)) out))))
      (if (> gone 0) (princ (strcat "\n" (itoa gone) " cable(s) with an end at no pole taken away.")))
      (princ (strcat "\n" (itoa n) " cable(s) drawn, " (rtos (/ tot (ms-scale)) 2 1) " m, to join " (itoa (length poles)) " poles and controllers."))
      (if (and far (> far (* 5.0 (ms-scale))))
        (princ (strcat "\nCHECK: the controller is " (rtos (/ far (ms-scale)) 2 1) " m from its nearest pole. Its cables run along the ground to it.")))
      (if (not ctl) (princ "\nCHECK: there is no Urban 64 controller, so the poles are only joined to each other."))))
  (oldback))

;; pole + head
;; pole + head at the same point, each rotated from 0
(defun ms-pole-head (head / spt1 st hst f)
  (oldstuff)
  (ms-sig)
  (setq f (ms-scale))
  (setq st (ms-state "Mpole"))
  (setq hst (ms-state head))
  (setvar "attreq" 0)
  (ms-abs-angles)
  (prompt (strcat "\nInsert Mpole - " st ": "))
  (command "-insert" (ms-blockref "T_Signals" "Mpole" st) pause f f 0)
  (ms-rotate-north (entlast))
  (setq spt1 (cdr (assoc 10 (entget (entlast)))))
  (prompt (strcat "\nRotate " head " - " hst ": "))
  (command "-insert" (ms-blockref "T_Signals" head hst) spt1 f f 0)
  (ms-rotate-north (entlast))
  (oldback)
)
(defun c:Mphs () (ms-pole-head "Msec"))
(defun c:Mphp () (ms-pole-head "Mpri"))

;; Pole numbers (MSPoleNumber in the DLL, Mpno in the Lisp)
(defun c:MSPoleNumber (/ n s pt sc)
  (oldstuff)
  (ms-textstyle)
  (setq s (getstring "\nEnter number of first pole (1): "))
  (setq n (if (= s "") 1 (atoi s)))
  (if (and (/= s "") (= n 0))
    (alert "Please enter a valid number")
    (progn
      (if *MS-U64* (ms-u64-set "PoleNumbers") (ms-layer (ReturnPoleNumberLayer) (ReturnPoleNumberColour)))
      (ms-refresh-block "Generated" "Pole_Number" nil)   ; older copies had the number set high
      (setq sc (* (ms-scale) (/ (ms-num "PoleNumberScale" 100.0) 100.0)))
      (while (setq pt (getpoint "\nSelect Position Of Pole Number <Enter to finish>: "))
        (ms-insert-at "Generated" "Pole_Number" nil pt sc 0 (list (itoa n)))
        (setq n (1+ n))
      )
    )
  )
  (oldback)
)
(defun c:Mpno () (c:MSPoleNumber))

;; Phase letters
(defun ms-letter (n) (if (< n 91) (chr n) (strcat (chr (- n 26)) "2")))

;; The same letter goes at every point picked until Enter, which goes on to the
;; next one. Enter again, with nothing placed for that letter, finishes.
(defun c:MSPhaseletter (/ n s pt sc more placed)
  (oldstuff)
  (ms-textstyle)
  (setq s (getstring "\nEnter First Phase Letter (A): "))
  (cond
    ((= s "") (setq n 65))
    ((= (strlen s) 1) (setq n (ascii (strcase s))))
    (T (setq n nil) (alert "Please enter a valid letter")))
  (if n
    (progn
      (if *MS-U64* (ms-u64-set "PhaseLetters") (ms-layer (ms-getd "PhaseLetterLayer" "MS_PhaseLetter") (ms-colour "PhaseLetterColour" 4)))
      (ms-refresh-block "Generated" "Phase_Letter" nil)  ; older copies had the letter set high
      (setq sc (* (ms-scale) (/ (ms-num "PhaseLetterScale" 75.0) 100.0)))
      (setq more T)
      (while (and more (<= n 97))
        (setq pt (getpoint (strcat "\nSelect Position Of Phase Letter " (ms-letter n) " <Enter "
                                   (if (and placed (< n 97)) (strcat "for " (ms-letter (1+ n))) "to finish") ">: ")))
        (cond (pt (ms-insert-at "Generated" "Phase_Letter" nil pt sc 0 (list (ms-letter n))) (setq placed T))
              (placed (setq n (1+ n) placed nil))
              (T (setq more nil)))
      )
    )
  )
  (oldback)
)

;; Louvers, tunnel hood and box signs attach to a selected signal head
(defun ms-pick-head (/ es d)
  (setq es (entsel "\nSelect the Signal Head: "))
  (if (and es (= (cdr (assoc 0 (setq d (entget (car es))))) "INSERT"))
    d
    (progn (princ "\nNot a valid block!") nil))
)

(defun ms-head-attach (base / d st blk ins)
  (oldstuff)
  (if (setq d (ms-pick-head))
    (progn
      (if (tblsearch "LAYER" (cdr (assoc 8 d))) (setvar "clayer" (cdr (assoc 8 d))))
      (setq st (ms-state base))
      (setq ins (ms-insert-at "T_Signals" base st (cdr (assoc 10 d)) (ms-block-factor base)
                              (ms-deg (cdr (assoc 50 d))) nil))
      (ms-combine (list (cdr (assoc -1 d)) ins) (cdr (assoc 10 d)) (cdr (assoc 50 d)))
    )
  )
  (oldback)
)
(defun c:HLouver () (ms-head-attach "HLouvers"))
;; High level signal: a second head of the same type as the one picked, set
;; *ms-highlevel-offset* metres further out along the way the head faces, at
;; the same angle, combined with it into one MS- block.
(setq *ms-highlevel-offset* 1.1)

;; the signal head in a block reference: (name rotation scale) of the head,
;; looking inside MS- combined blocks; rotation and scale are in the drawing
(defun ms-find-head (n rot sc depth / b e d r)
  (cond
    ((wcmatch n "Mpri-*,Msec-*") (list n rot sc))
    ((and (wcmatch (strcase n) "MS-*") (< depth 10) (setq b (tblsearch "BLOCK" n)))
     (setq e (cdr (assoc -2 b)))
     (while (and e (null r))
       (setq d (entget e))
       (if (= (cdr (assoc 0 d)) "INSERT")
         (setq r (ms-find-head (cdr (assoc 2 d)) (+ rot (cdr (assoc 50 d)))
                               (* sc (cdr (assoc 41 d))) (1+ depth))))
       (setq e (entnext e)))
     r)))

(defun c:MHighLevel (/ d h pt ab ad new pick base st blk)
  (oldstuff)
  ;; the second head: *MS-HIGHLEVEL* from the ribbon's picker is "MATCH" or
  ;; ("Mpri" . state) / ("Msec" . state); otherwise ask
  (setq pick *MS-HIGHLEVEL* *MS-HIGHLEVEL* nil)
  (if (null pick)
    (progn
      (initget "Match Primary Secondary")
      (setq pick (getkword "\nSecond head: match the existing head, or a Primary or Secondary head [Match/Primary/Secondary] <Match>: "))
      (cond ((or (null pick) (= pick "Match")) (setq pick "MATCH"))
            (T (setq base (if (= pick "Primary") "Mpri" "Msec"))
               (setq pick (cons base (ms-state base)))))))
  (if (setq d (ms-pick-head))
    (if (setq h (ms-find-head (cdr (assoc 2 d)) (cdr (assoc 50 d)) (cdr (assoc 41 d)) 0))
      (progn
        (if (tblsearch "LAYER" (cdr (assoc 8 d))) (setvar "clayer" (cdr (assoc 8 d))))
        ;; the block to insert: the picked head's own block, or the chosen type
        ;; (the drawing's block when it has one, else the block file)
        (setq blk (if (= pick "MATCH") (car h) (ms-blockref "T_Signals" (car pick) (cdr pick))))
        ;; the head is drawn facing north, so it faces its rotation + 90 degrees
        (setq pt (polar (cdr (assoc 10 d)) (+ (cadr h) (/ pi 2)) (* *ms-highlevel-offset* (ms-scale))))
        (setq ab (getvar "angbase") ad (getvar "angdir"))
        (ms-abs-angles)
        (setvar "osmode" 0)
        (setvar "attreq" 0)
        (command "_.-insert" blk pt (caddr h) (caddr h) (ms-deg (cadr h)))
        (setq new (entlast))
        (setvar "attreq" oldattreq)
        (setvar "angbase" ab) (setvar "angdir" ad)
        (ms-combine (list (cdr (assoc -1 d)) new) (cdr (assoc 10 d)) (cdr (assoc 50 d))))
      (princ "\nThat is not a primary or secondary signal head.")))
  (oldback)
  (princ)
)

(defun c:VLouver () (ms-head-attach "VLouvers"))
(defun c:MSTUNNEL () (ms-head-attach "TunnelHood"))

;; A block name MS-XXXXXXXXX (9 random hex digits) not yet in the drawing.
;; CADCraft's Lisp has no clock or random function, so the digits come from,
;; in order: the system's random UUID (Linux); a supply of random names the
;; ribbon hands over when it connects (*ms-hex-pool*, any system); failing
;; both, a counter kept in CADCraft/ms-blockno.txt so it never starts again.
(defun ms-hex-name (/ n f u)
  (while (or (not n) (tblsearch "BLOCK" n))
    (setq u nil)
    (if (and (findfile "/proc/sys/kernel/random/uuid")
             (setq f (open "/proc/sys/kernel/random/uuid" "r")))
      (progn (setq u (read-line f)) (close f)))
    (cond
      ((and u (> (strlen u) 9))
       (setq n (strcat "MS-" (strcase (substr u 1 8)) (strcase (substr u 10 1)))))
      (*ms-hex-pool*
       (setq n (strcat "MS-" (car *ms-hex-pool*)) *ms-hex-pool* (cdr *ms-hex-pool*)))
      (T (setq n (ms-hex-count (ms-next-blockno))))))
  n
)

;; the next number from CADCraft/ms-blockno.txt (kept between sessions)
(defun ms-next-blockno (/ path f k)
  (setq path (ms-path "CADCraft/ms-blockno.txt") k 0)
  (if (and (findfile path) (setq f (open path "r")))
    (progn (setq k (atoi (read-line f))) (close f)))
  (setq k (1+ (max k (if *ms-hexn* *ms-hexn* 0))) *ms-hexn* k)
  (if (setq f (open path "w")) (progn (write-line (itoa k) f) (close f)))
  k
)

;; MS- plus 9 hex digits counting up (used only without a random source)
(defun ms-hex-count (k / h s)
  (setq h "0123456789ABCDEF" s "")
  (repeat 9 (setq s (strcat (substr h (1+ (rem k 16)) 1) s) k (/ k 16)))
  (strcat "MS-" s)
)

;; Replace the given entities with one insert of a new MS-XXXXXXXXX block,
;; based at pt and inserted at pt with the picked block's own rotation (rot,
;; radians), so the new block reports the real angle and nothing moves.
;; Returns the insert.
(defun ms-combine (ents pt rot / ss name deg ab ad)
  (setq ss (ssadd) name (ms-hex-name) deg (ms-deg rot)
        ab (getvar "angbase") ad (getvar "angdir"))
  (ms-abs-angles)
  (foreach e ents (if e (ssadd e ss)))
  (if (/= deg 0) (command "_.rotate" ss "" pt (- deg)))   ; to the block's own frame
  (command "_.-block" name pt ss "")
  (setvar "attreq" 0)
  (command "_.-insert" name pt 1 1 deg)
  (setvar "attreq" oldattreq)
  (setvar "angbase" ab) (setvar "angdir" ad)
  (princ (strcat "\nCombined into block " name "."))
  (entlast)
)

;; Box sign: up to four plates TL, BL, TR, BR
(setq *ms-boxsign-codes* '("NUT" "NLT" "NRT" "BO" "AHO" "TL" "TR" "EXB"))

(defun ms-ask-plate (pos / s)
  (setq s (getstring (strcat "\n" pos " plate [NUT/NLT/NRT/BO/AHO/TL/TR/EXB or any text] <none>: ")))
  (if (= s "") nil (strcase s))
)

(defun c:BoxSign (/ plates vis tl bl tr br d ins)
  (oldstuff)
  (if *MS-BOXSIGN*
    (setq plates *MS-BOXSIGN* *MS-BOXSIGN* nil)
    (setq plates (list (ms-ask-plate "Top left") (ms-ask-plate "Bottom left")
                       (ms-ask-plate "Top right") (ms-ask-plate "Bottom right"))))
  (setq tl (nth 0 plates) bl (nth 1 plates) tr (nth 2 plates) br (nth 3 plates))
  (setq vis "")
  (if tl (setq vis "TL"))
  (if bl (setq vis (strcat vis " BL")))
  (if tr (setq vis (strcat vis " TR")))
  (if br (setq vis (strcat vis " BR")))
  (setq vis (vl-string-trim " " vis))
  (cond
    ((= vis "") (princ "\nNo plates chosen."))
    ((setq d (ms-pick-head))
     (if (tblsearch "LAYER" (cdr (assoc 8 d))) (setvar "clayer" (cdr (assoc 8 d))))
     (ms-refresh-block "T_Signals" "MiniSigsBoxSignNew" vis)
     (setq ins (ms-insert-at "T_Signals" "MiniSigsBoxSignNew" vis (cdr (assoc 10 d)) (* (ms-scale) (ms-pct "BoxSignScale"))
                             (ms-deg (cdr (assoc 50 d))) (vl-remove-if (quote null) plates)))
     (ms-set-attribs ins (list (cons "POSITIONTL" (if tl tl "")) (cons "POSITIONBL" (if bl bl ""))
                               (cons "POSITIONTR" (if tr tr "")) (cons "POSITIONBR" (if br br ""))))
     (ms-combine (list (cdr (assoc -1 d)) ins) (cdr (assoc 10 d)) (cdr (assoc 50 d)))
    )
  )
  (oldback)
)

;;; ==========================================================================
;;;  Lines
;;; ==========================================================================

(if (not L_Scale) (setq L_Scale (/ 1.0 (getvar "ltscale"))))

(defun c:Mscale (/ a)
  (setq a (getreal "\nEnter new line type value: "))
  (if a (if (or (> a 10) (< a 0)) (setq L_Scale 0) (setq L_Scale a)))
  (princ)
)

(defun T_lines ()
  (setq Lines_Layer (ReturnLiningLayer))
  (setq Lines_Colour (ReturnLiningColour))
  (ms-layer Lines_Layer Lines_Colour)
)

(defun T_Ltype (a) (ms-load-ltype a))

;; total length rounded to whole dash/gap repeats (from Draw_Lt / Mrsz)
;; (linetype mark repeat) in metres at scale 1
(setq *ms-lt-pat* '(("4-2" 4 6) ("6-3" 6 9) ("1-5" 1 6) ("1-1" 1 2) ("2-4" 2 6) ("1-3" 1 4)
                    ("2-7" 2 9) ("3-6" 3 9) ("600-300" 0.6 0.9) ("300-150" 0.3 0.45)
                    ("TRAM2" 0.1 2.0) ("GIVEWAY" 0.6 0.9) ("5-5" 0.5 1.0)))
(defun ms-lt-total (lt len sc / r d p)
  (if (setq r (assoc (strcase lt) *ms-lt-pat*))
    (progn (setq d (cadr r) p (caddr r))
           ;; 1 mm short still counts as a whole repeat, so a line already the
           ;; right length (give or take rounding) keeps its last dash
           (+ (* (fix (+ (/ (- len (* sc d)) (* sc p)) (/ 0.001 p))) (* sc p)) (* sc d))))
)

(defun ms-ltype-of (e / v)
  (setq v (cdr (assoc 6 (entget e))))
  (if v v (cdr (assoc 6 (tblsearch "LAYER" (cdr (assoc 8 (entget e)))))))
)

(defun ms-fix-length (e pick scale step / v r len)
  (setq len (ms-curve-length e) v (ms-lt-total (ms-ltype-of e) len scale))
  ;; step (Mrsz): a line already the right length loses one mark and gap at
  ;; the end picked, down to a single mark
  (if (and v step (<= (abs (- v len)) (* 0.001 scale))
           (setq r (assoc (strcase (ms-ltype-of e)) *ms-lt-pat*))
           (> (- v (* scale (caddr r))) (* scale (cadr r) 0.5)))
    (setq v (- v (* scale (caddr r)))))
  (if v
    (progn
      (if (and (> v 0) (> (abs (- v len)) (* 0.001 scale)))
        (ms-set-length e v (ms-pick-end e pick)))
      (ms-plinegen e)
      (if (> L_Scale 0) (command "_.chprop" e "" "_S" scale ""))
      T)
    (progn (alert "No matching Linetypes!") nil))
)

;; the end of a line or polyline on the side of pick, measured along it (arcs
;; included): LENGTHEN changes the end nearest its pick in a straight line,
;; which on a bending line can be the far end, so it is given the end itself
(defun ms-pick-end (e pick / segs u)
  (if (= (cdr (assoc 0 (entget e))) "ARC")
    (if (< (distance (ms-2d pick) (ms-start-point e)) (distance (ms-2d pick) (ms-end-point e)))
      (ms-start-point e)
      (ms-end-point e))
    (progn
      (setq segs (ms-al-segs e) u (car (ms-lt-param segs (ms-2d pick))))
      (if (< (ms-al-chain segs u) (/ (ms-curve-length e) 2.0))
        (ms-start-point e)
        (ms-end-point e)))))

;; draw a lining polyline, then round its length to the linetype pattern
(defun Draw_Lt (a b / z prev-ent scale)
  (setvar "celtype" a)
  (setvar "cecolor" "BYLAYER")
  (setq scale (ReturnScale))
  (setq prev-ent (entlast) z nil)
  (vl-cmdf "_.pline")
  (while (not (zerop (getvar "cmdactive")))
    (princ "\nSpecify next point [Arc/Halfwidth/Length/Undo]: ")
    (vl-cmdf pause)
    (if (not z) (progn (setq z T) (vl-cmdf "w" (ms-lw scale) (ms-lw scale))))
  )
  (if (not (eq prev-ent (entlast)))
    (progn (ms-fix-length (entlast) (getvar "lastpoint") scale nil)
           (if *ms-lcol* (command "_.chprop" (entlast) "" "_C" *ms-lcol* ""))))
  (princ)
)

;; draw line with no resize
(defun Draw_Lt1 (a b)
  (setvar "celtype" a)
  (setvar "cecolor" "BYLAYER")
  (command "_.pline" pause "w" b b)
  (while (not (zerop (getvar "cmdactive"))) (command pause))
  (ms-plinegen (entlast))
  (if (> L_Scale 0) (command "_.chprop" (entlast) "" "_S" (ReturnScale) ""))
)

(defun c:Mllt ()
  (foreach a '("4-2" "6-3" "1-5" "2-7" "1-1" "2-4" "3-6" "1-3" "600-300" "300-150" "Stp2" "Stp3"
               "Giveway" "studs" "Rib250" "Rib500" "Tram2") (ms-load-ltype a))
  (princ "\nMini Signals linetypes loaded.")
  (princ)
)

;; Longitudinal lines (TSRGD 2016 Schedule 11 Part 4). Each asks for one of the
;; widths its diagram allows (remembered per line type for the session), then
;; draws a polyline whose length is rounded to whole mark/gap repeats (Mrsz
;; rounds an existing line the same way).
(defun ms-lw (scale) (if *ms-lw* *ms-lw* (* 0.1 scale)))

(defun ms-ask-width (lt widths / k d)
  (setq d (cdr (assoc lt *ms-widths*)))
  (if (not (member d widths)) (setq d (car widths)))
  (if (cdr widths)
    (progn
      (initget (apply 'strcat (mapcar '(lambda (w) (strcat w " ")) widths)))
      (setq k (getkword (strcat "\nLine width in mm [" (apply 'strcat (cdr (apply 'append (mapcar '(lambda (w) (list "/" w)) widths))))
                                "] <" d ">: ")))
      (if k (setq d k))))
  (setq *ms-widths* (cons (cons lt d) (vl-remove-if '(lambda (x) (= (car x) lt)) *ms-widths*)))
  (atof d)
)

(defun ms-lining-w (lt widths col)
  (oldstuff) (T_Lines) (T_Ltype lt)
  (setq *ms-lw* (* (/ (ms-ask-width lt widths) 1000.0) (ReturnScale)) *ms-lcol* col)
  (Draw_Lt lt "0.1")
  (setq *ms-lw* nil *ms-lcol* nil)
  (oldback)
)
(defun ms-lining (lt widths) (ms-lining-w lt widths nil))

(defun c:M1-1 () (ms-lining "1-1" '("100" "150" "200" "250" "300")))  ; items 1 and 10, diagrams 1003.1 (200/300) and 1010
(defun c:M4-2 () (ms-lining "4-2" '("100" "150")))          ; item 2, diagram 1004
(defun c:M6-3 () (ms-lining "6-3" '("100" "150")))          ; item 3, diagram 1004.1
(defun c:M1-5 () (ms-lining "1-5" '("100" "150")))          ; item 4, diagram 1005
(defun c:M2-7 () (ms-lining "2-7" '("100" "150")))          ; item 5, diagram 1005.1
(defun c:M2-4 () (ms-lining "2-4" '("100" "150" "50")))     ; item 6, diagram 1008 (50 on a cycle track)
(defun c:M3-6 () (ms-lining "3-6" '("100" "150")))          ; item 7, diagram 1008.1
(defun c:M600-300 () (ms-lining "600-300" '("100" "150" "200")))  ; item 8, diagram 1009A
(defun c:M300-150 () (ms-lining "300-150" '("100")))        ; item 9, diagram 1009B
(defun c:M1-3 () (ms-lining "1-3" '("100" "150")))          ; from the original Mini Signals
(defun c:MTramStuds () (ms-lining-w "Tram2" '("100") (itoa (ReturnYellowColour)))) ; item 36, diagram 1066: yellow studs 2 m apart

;; Solid edge line, item 11 diagram 1012.1 (not rounded: it has no gaps)
(defun c:MEdge (/ w)
  (oldstuff) (T_Lines)
  (setq w (* (/ (ms-ask-width "EDGE" '("100" "150" "200")) 1000.0) (ReturnScale)))
  (Draw_Lt1 "Continuous" w)
  (oldback)
)

;; Edge line with raised ribs, items 12 and 13, diagrams 1012.2 and 1012.3: the
;; solid line, then the ribs as a grey dotted line along its middle
(defun c:MEdgeRib (/ w k lt e d sc)
  (oldstuff) (T_Lines)
  (setq sc (ReturnScale))
  (setq w (* (/ (ms-ask-width "EDGERIB" '("200" "150")) 1000.0) sc))
  (initget "250 500")
  (setq k (getkword "\nRib spacing in mm [250/500] <500>: "))
  (setq lt (if (= k "250") "Rib250" "Rib500"))
  (T_Ltype lt)
  (setq e (entlast))
  (Draw_Lt1 "Continuous" w)
  (if (not (eq e (entlast)))
    (progn
      (setq d (vl-remove-if '(lambda (x) (member (car x) '(-1 5 6 62 43 330))) (entget (entlast))))
      (entmake (append d (list (cons 43 (* 0.6 w)))))
      (ms-plinegen (entlast))
      (command "_.chprop" (entlast) "" "_LT" lt "_C" "8" "_S" sc "")))
  (oldback)
)

(defun c:Mstp2 () (oldstuff) (T_Lines) (T_Ltype "Stp2") (Draw_Lt1 "Stp2" (* 0.2 (ReturnScale))) (oldback))
(defun c:Mstp3 () (oldstuff) (T_Lines) (T_Ltype "Stp3") (Draw_Lt1 "Stp3" (* 0.3 (ReturnScale))) (oldback))

;; studs along a line
(defun ms-studs (spt1 spt2 scale / ang dist len off pt1 pt2 e)
  (setq ang (angle spt1 spt2) dist (distance spt1 spt2))
  (setq len (+ (* (fix (/ (- dist (* scale 1.1)) (* scale 0.6))) (* scale 0.6)) (* scale 0.1)))
  (setq off (* (- dist len) 0.5))
  (setq pt1 (polar spt1 ang off) pt2 (polar spt1 ang (- dist off)))
  (setq e (ms-pline (list pt1 pt2) (* scale 0.1) nil))
  (ms-plinegen e)
  (if (> L_Scale 0) (command "_.chprop" e "" "_S" scale ""))
  e
)

(defun c:Mstds (/ scale spt1 spt2)
  (oldstuff)
  (T_Lines)
  (T_Ltype "studs")
  (setq scale (ReturnScale))
  (setvar "celtype" "studs")
  (setq spt1 (getpoint "\nEnter first point: "))
  (if spt1 (setq spt2 (getpoint spt1 "\nEnter second point: ")))
  (if spt2 (progn (setvar "osmode" 0) (ms-studs spt1 spt2 scale)))
  (oldback)
)

;; adjust line length
;; one line at a time: each line of a double (give way, broken lines) is
;; picked and rounded on its own, at the end picked; a line already the right
;; length loses one mark and gap there, so each pick takes a dash off
(defun c:Mrsz (/ es scale l0 typ)
  (setq scale (ReturnScale))
  (while (setq es (entsel "\nSelect a line, polyline or arc near the end to shorten: "))
    (setq typ (cdr (assoc 0 (entget (car es)))))
    (cond
      ((not (member typ '("LWPOLYLINE" "LINE" "ARC")))
       (princ (strcat "\nThat is a " typ ": pick a line, polyline or arc.")))
      ((and (= typ "LWPOLYLINE") (= 1 (logand 1 (cdr (assoc 70 (entget (car es)))))))
       (princ "\nThat polyline is closed: it has no end to shorten."))
      (T
       (setq l0 (ms-curve-length (car es)))
       (if (ms-fix-length (car es) (cadr es) scale T)
         (princ (strcat "\nLength " (rtos (/ l0 scale) 2 2) " m, now "
                        (rtos (/ (ms-curve-length (car es)) scale) 2 2) " m (" (ms-ltype-of (car es)) ")."))))))
  (princ)
)

;;; Arrows, give way, zig-zags (blocks)
(defun ms-lining-block (base) (oldstuff) (T_Lines) (ms-insert "T_Lines" base nil nil) (oldback))
(defun c:Marw () (ms-lining-block "Marw"))
(defun c:M6arw () (ms-lining-block "M6arw"))
(defun c:Mdea () (ms-lining-block "Mdea"))
(defun c:Mmerg () (ms-lining-block "Mmerg"))
(defun c:Mbike () (ms-lining-block "Mbike"))           ; item 28, diagram 1057
(defun c:M9arw () (ms-lining-block "M9arw"))           ; item 20, diagram 1038 (9 m)
(defun c:Mturn () (ms-lining-block "Mturn"))           ; item 21, diagram 1038.1
(defun c:Mcyclearw () (ms-lining-block "Mcyclearw"))   ; item 32, diagram 1059
(defun c:Mslow () (ms-lining-block "Mslow"))           ; item 15, diagram 1024
(defun c:Mkeepclear () (ms-lining-block "Mkeepclear")) ; item 16, diagram 1026
(defun c:Mlook () (ms-lining-block "Mlook"))           ; item 18, diagram 1029
(defun c:Mend () (ms-lining-block "Mend"))             ; item 30, diagram 1058
(defun c:Mcycleslow () (ms-lining-block "Mcycleslow")) ; item 31, diagram 1058.1
(defun c:Mhump () (ms-lining-block "Mhump"))           ; item 33, diagram 1062
(defun c:Mkeepapart () (ms-lining-block "Mkeepapart")) ; item 34, diagram 1064
(defun c:Mspeed () (ms-lining-block "Mspeed"))         ; Sch 10 Pt 2 item 9, diagram 1065
(defun c:Mgw () (ms-lining-block "Mgw"))

;;; Road text: destinations (item 19, diagram 1035), cycle route numbers
;;; (item 29, diagram 1057.1) or any other legend, in tall narrow letters that
;;; read along the direction of travel. Lines are separated by "/"; the first
;;; line is the one furthest from the driver.
(defun ms-road-style ()
  ;; the bold style the road word blocks use
  (if (not (tblsearch "STYLE" "MS_Road"))
    (entmake '((0 . "STYLE") (100 . "AcDbSymbolTableRecord") (100 . "AcDbTextStyleTableRecord")
               (2 . "MS_Road") (70 . 0) (40 . 0.0) (41 . 1.0) (50 . 0.0) (71 . 0) (42 . 1.0)
               (3 . "arialbd.ttf") (4 . ""))))
  (if (tblsearch "STYLE" "MS_Road") "MS_Road" "Standard")
)

(defun c:MRoadText (/ txt lines h k p1 p2 ang sc gap y i st wf pt)
  (oldstuff) (T_Lines)
  (setq sc (ReturnScale))
  (setq txt (getstring T "\nEnter the text, with / between lines (e.g. YORK/ST): "))
  (if (/= txt "")
    (progn
      (setq lines nil)
      (while (setq i (vl-string-search "/" txt))
        (setq lines (append lines (list (substr txt 1 i))) txt (substr txt (+ i 2))))
      (setq lines (vl-remove "" (append lines (list txt))))
      (initget "705 1035 1600 2800")
      (setq k (getkword (strcat "\nLetter height in mm [705/1035/1600/2800] <" (if *ms-rt-h* *ms-rt-h* "1600") ">: ")))
      (if k (setq *ms-rt-h* k))
      (if (null *ms-rt-h*) (setq *ms-rt-h* "1600"))
      (setq h (* (/ (atof (if *ms-rt-h* *ms-rt-h* "1600")) 1000.0) sc) gap (* 0.625 h))
      (setq p1 (getpoint "\nEnter the middle of the bottom line of text (nearest the driver): "))
      (if p1 (setq p2 (getpoint p1 "\nEnter a point in the direction of travel: ")))
      (if p2
        (progn
          (setvar "osmode" 0)
          (setq ang (angle p1 p2) y 0.0 st (ms-road-style)
                wf (if (< (atof *ms-rt-h*) 1500) 0.5 0.4))      ; cycle lettering is less narrow
          (foreach ln (reverse lines)
            (setq pt (polar (ms-2d p1) ang y))
            (entmake (list '(0 . "TEXT") (cons 8 (getvar "clayer")) (cons 10 pt) (cons 11 pt)
                           (cons 40 h) (cons 41 wf) (cons 1 (strcase ln)) (cons 50 (- ang (/ pi 2.0)))
                           (cons 7 st) '(72 . 1) '(73 . 0)))
            (setq y (+ y h gap)))))))
  (oldback)
  (princ)
)

;;; H bar (item 17, diagram 1026.1): a line across an entrance or dropped kerb,
;;; 500 to 1000 from the kerb, with a short bar across each end
(defun c:MHBar (/ sc w p1 p2 a tk)
  (oldstuff) (T_Lines)
  (setq sc (ReturnScale))
  (setq w (* (/ (ms-ask-width "HBAR" '("100" "75" "50")) 1000.0) sc) tk (* 0.15 sc))
  (setq p1 (getpoint "\nEnter one end of the bar: "))
  (if p1 (setq p2 (getpoint p1 "\nEnter the other end: ")))
  (if p2
    (progn
      (setvar "osmode" 0)
      (setq p1 (ms-2d p1) p2 (ms-2d p2) a (+ (angle p1 p2) (/ pi 2.0)))
      (ms-hatch-line p1 p2 w)
      (ms-hatch-line (polar p1 a tk) (polar p1 (+ a pi) tk) w)
      (ms-hatch-line (polar p2 a tk) (polar p2 (+ a pi) tk) w)))
  (oldback)
  (princ)
)

;;; Transverse yellow bars (item 35, diagram 1067) on the approach to a
;;; roundabout: 600 wide bars across the carriageway, 150 short of each edge,
;;; closer together towards the roundabout. The spacings are not in the
;;; regulations (see Traffic Signs Manual Chapter 5): enter the gap at each end
;;; and the gaps change evenly between them.
;; ---------------------------------------------------------------------------
;; Yellow box junction marking, diagram 1043 (TSRGD 2016 S9-6-25), set out as
;; Traffic Signs Manual chapter 5 (2018) section 8.4 and figures 8-1, 8-2, 8-6:
;;   boundary line 200 mm wide (the drawn outline is its outer edge);
;;   diagonals 150 mm wide, criss-crossed at right angles, about 2 m apart
;;   where the shortest side is under 9 m, 2.5 m where it is 9 m or more;
;;   the diagonals are at 45 deg to the first side drawn (P-Y): the notional
;;   box is squared up so PX = PY = YQ (8.4.2, figure 8-6) and one set runs
;;   through P, the other through Y; on a roundabout or narrowing the first
;;   side should be the transverse line at the exit (8.4.4).
;; The user picks a closed polyline (kept) or presses Enter and draws one (arcs
;; allowed; replaced); the marking goes on the lining layer in the yellow lines colour.
;; ---------------------------------------------------------------------------
(defun ms-yb-verts (e / d out p b)          ; ((pt . bulge) ...) of an LWPOLYLINE
  (setq d (entget e))
  (foreach x d
    (cond ((= (car x) 10) (if p (setq out (cons (cons p b) out))) (setq p (ms-2d (cdr x)) b 0.0))
          ((= (car x) 42) (setq b (cdr x)))))
  (if p (setq out (cons (cons p b) out)))
  ;; drop repeated points, e.g. an outline that ends back on its first point
  (setq out (reverse out) d nil)
  (foreach v out
    (if (not (and d (equal (car v) (car (car d)) 1e-6))) (setq d (cons v d))))
  (setq d (reverse d))
  (while (and (cdr d) (equal (car (last d)) (car (car d)) 1e-6))
    (setq d (reverse (cdr (reverse d)))))
  (ms-yb-straighten d))

;; drop a point lying on the straight line between its neighbours (also where
;; the outline doubles back on itself), and any point that then repeats
(defun ms-yb-straighten (vb / go n i a v c out)
  (setq go T)
  (while (and go (> (length vb) 3))
    (setq go nil n (length vb) i 0 out nil)
    (while (< i n)
      (setq a (nth (rem (+ i n -1) n) vb) v (nth i vb) c (nth (rem (1+ i) n) vb))
      (if (and (not go) (= (cdr a) 0.0) (= (cdr v) 0.0)
               (or (equal (car v) (car c) 1e-6)
                   (< (abs (- (* (- (car (car v)) (car (car a))) (- (cadr (car c)) (cadr (car a))))
                              (* (- (cadr (car v)) (cadr (car a))) (- (car (car c)) (car (car a))))))
                      (* 1e-9 (max 1.0 (* (distance (car a) (car v)) (distance (car a) (car c))))))))
        (setq go T)
        (setq out (cons v out)))
      (setq i (1+ i)))
    (setq vb (reverse out)))
  vb)

(defun ms-yb-flatten (vb / out n i p q b th r c s k m)   ; arcs to short chords
  (setq n (length vb) i 0)
  (while (< i n)
    (setq p (car (nth i vb)) b (cdr (nth i vb)) q (car (nth (rem (1+ i) n) vb)))
    (setq out (cons p out))
    (if (> (abs b) 1e-9)
      (progn
        (setq th (* 4.0 (atan b))
              r (/ (distance p q) (* 2.0 (sin (/ th 2.0))))
              c (polar p (+ (angle p q) (- (/ pi 2.0) (/ th 2.0))) r)
              s (angle c p)
              m (max 2 (fix (+ 0.999 (/ (abs th) (/ pi 36.0)))))
              k 1)
        (while (< k m)
          (setq out (cons (polar c (+ s (* th (/ (float k) m))) (abs r)) out) k (1+ k)))))
    (setq i (1+ i)))
  (reverse out))

(defun ms-yb-area (pts / a i n p q)          ; signed area (+ anticlockwise)
  (setq a 0.0 n (length pts) i 0)
  (while (< i n)
    (setq p (nth i pts) q (nth (rem (1+ i) n) pts)
          a (+ a (- (* (car p) (cadr q)) (* (car q) (cadr p)))) i (1+ i)))
  (/ a 2.0))

(defun ms-yb-inset (pts d / n i p0 p1 p2 a1 a2 r q)   ; anticlockwise polygon moved in by d
  (setq n (length pts) i 0)
  (while (< i n)
    (setq p0 (nth (rem (+ i n -1) n) pts) p1 (nth i pts) p2 (nth (rem (1+ i) n) pts)
          a1 (+ (angle p0 p1) (/ pi 2.0)) a2 (+ (angle p1 p2) (/ pi 2.0)))
    (setq q (inters (polar p0 a1 d) (polar p1 a1 d) (polar p1 a2 d) (polar p2 a2 d) nil))
    (setq r (cons (if q (ms-2d q) (polar p1 a2 d)) r) i (1+ i)))
  (reverse r))

(defun ms-yb-clip (o u poly / n i p q sp sq ts out)   ; pieces of line o+t.u inside poly
  (setq n (length poly) i 0)
  (defun ms-yb-cr (v) (- (* (car u) (- (cadr v) (cadr o))) (* (cadr u) (- (car v) (car o)))))
  (while (< i n)
    (setq p (nth i poly) q (nth (rem (1+ i) n) poly) sp (ms-yb-cr p) sq (ms-yb-cr q))
    (if (/= (> sp 0) (> sq 0))
      (setq ts (cons (+ (* (car u) (- (+ (car p) (* (- (car q) (car p)) (/ sp (- sp sq)))) (car o)))
                        (* (cadr u) (- (+ (cadr p) (* (- (cadr q) (cadr p)) (/ sp (- sp sq)))) (cadr o))))
                     ts)))
    (setq i (1+ i)))
  (setq ts (vl-sort ts '<))
  (while (cdr ts)
    (setq out (cons (list (car ts) (cadr ts)) out) ts (cddr ts)))
  out)

;; distance from point m to the nearest side of poly
(defun ms-yb-edge-dist (m poly / n i p q dx dy t0 best d)
  (setq n (length poly) i 0)
  (while (< i n)
    (setq p (nth i poly) q (nth (rem (1+ i) n) poly) dx (- (car q) (car p)) dy (- (cadr q) (cadr p)))
    (setq t0 (if (> (+ (* dx dx) (* dy dy)) 0)
               (max 0.0 (min 1.0 (/ (+ (* dx (- (car m) (car p))) (* dy (- (cadr m) (cadr p)))) (+ (* dx dx) (* dy dy)))))
               0.0))
    (setq d (distance m (list (+ (car p) (* t0 dx)) (+ (cadr p) (* t0 dy)))))
    (setq best (if best (min best d) d) i (1+ i)))
  best)

(defun ms-yb-stripes (base ang sp poly hw minlen / u nv dmin dmax d k pc o n m)
  ;; parallel stripes at angle ang, one through base, sp apart, inside poly
  (setq u (list (cos ang) (sin ang)) nv (list (- (sin ang)) (cos ang)) n 0)
  (foreach v poly
    (setq d (+ (* (car nv) (- (car v) (car base))) (* (cadr nv) (- (cadr v) (cadr base)))))
    (setq dmin (if dmin (min dmin d) d) dmax (if dmax (max dmax d) d)))
  (setq k (fix (/ dmin sp)) k (if (> (* k sp) dmin) k (1+ k)) k (1- k))
  (while (<= (* k sp) dmax)
    (setq o (list (+ (car base) (* (car nv) k sp)) (+ (cadr base) (* (cadr nv) k sp))))
    (foreach pc (ms-yb-clip o u poly)
      ;; skip a piece that only runs along the boundary (e.g. a 45 deg cut corner):
      ;; one whose quarter, middle and three-quarter points are all near the boundary
      (setq m (vl-remove-if '(lambda (f / x)
                               (setq x (+ (car pc) (* f (- (cadr pc) (car pc)))))
                               (<= (ms-yb-edge-dist (list (+ (car o) (* (car u) x)) (+ (cadr o) (* (cadr u) x))) poly)
                                   (* 2.0 hw)))
                            '(0.25 0.5 0.75)))
      (if (and (> (- (cadr pc) (car pc)) minlen) m)
        (progn
          (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 (getvar "clayer")) (cons 62 (ReturnYellowColour))
                         '(100 . "AcDbPolyline") '(90 . 2) '(70 . 0) (cons 43 hw)
                         (cons 10 (list (+ (car o) (* (car u) (car pc))) (+ (cadr o) (* (cadr u) (car pc)))))
                         (cons 10 (list (+ (car o) (* (car u) (cadr pc))) (+ (cadr o) (* (cadr u) (cadr pc)))))))
          (setq n (1+ n)))))
    (setq k (1+ k)))
  n)

;; draw the marking for outline e; ask the spacing when ask, else use the standard one.
;; Returns (diagonals spacing), or nil.
(defun ms-yb-make (e sc ask / vb pts poly mid sides sp4 short sp a1 base n i)
  (setq vb (ms-yb-verts e) pts (ms-yb-flatten vb))
  (setq base (car (nth 0 vb)) mid (car (nth 1 vb)))   ; the first side, P-Y
  (if (< (ms-yb-area pts) 0) (setq pts (reverse pts) vb (reverse vb)))
  (cond
    ((< (length pts) 3) (princ "\nThe box needs at least three corners.") nil)
    (T
     ;; spacing from the shortest side, leaving out cut-away corners (under a quarter of the longest)
     (setq sides nil i 0)
     (while (< i (length vb))
       (setq sides (cons (/ (distance (car (nth i vb)) (car (nth (rem (1+ i) (length vb)) vb))) sc) sides) i (1+ i)))
     (setq i (* 0.25 (apply 'max sides)))
     (setq short (apply 'min (vl-remove-if '(lambda (s) (< s i)) sides)))
     (setq sp4 (if (< short 9.0) 2.0 2.5))
     (if ask
       (progn
         (initget 6)
         (setq sp (getreal (strcat "\nSpacing of the diagonals in metres (shortest side "
                                   (rtos short 2 1) " m) <" (rtos sp4 2 1) ">: ")))))
     (if (null sp) (setq sp sp4))
     ;; 8.4.2: the notional box is squared up (PX = PY = YQ), so the diagonals are at
     ;; 45 deg to the first side P-Y: X-Y through Y, P-Q at right angles through P
     (setq a1 (+ (angle base mid) (/ pi 4.0)))
     ;; boundary: 200 wide, its centre 100 inside the outline
     (setq poly (ms-yb-inset pts (* 0.1 sc)))
     (setvar "celtype" "Continuous")
     (entmake (append (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 (getvar "clayer")) (cons 62 (ReturnYellowColour))
                            '(100 . "AcDbPolyline") (cons 90 (length poly)) '(70 . 1) (cons 43 (* 0.2 sc)))
                      (mapcar '(lambda (q) (cons 10 q)) poly)))
     ;; diagonals: 150 wide, ending on the boundary's centre line (hidden in the boundary)
     (setq n (+ (ms-yb-stripes base a1 (* sp sc) poly (* 0.15 sc) (* 0.1 sc))
                (ms-yb-stripes mid (+ a1 (/ pi 2.0)) (* sp sc) poly (* 0.15 sc) (* 0.1 sc))))
     (list n sp))))

(defun c:MSYellowBox (/ sc pt e n prev drawn)
  (oldstuff) (T_Lines)
  (setq sc (ReturnScale) prev (entlast))
  (setvar "osmode" oldsnap)
  ;; as the double yellow lines: pick an existing outline, or Enter to draw one
  (while (and (null e) (setq pt (entsel "\nSelect a closed polyline for the box or <Enter> to draw it: ")))
    (if (= (cdr (assoc 0 (entget (car pt)))) "LWPOLYLINE")
      (if (< (length (ms-yb-verts (car pt))) 3)
        (princ "\nThe box needs at least three corners.")
        (setq e (car pt)))
      (princ "\nThe box must be a polyline.")))
  (if (null e)
    (progn
      (setvar "celtype" "Continuous")
      (vl-cmdf "_.pline")
      (while (not (zerop (getvar "cmdactive")))
        (princ "\nDraw the box, starting with a transverse side [Arc/Close/Undo]: ")
        (vl-cmdf pause))
      (if (not (eq prev (entlast))) (setq e (entlast) drawn T))))
  (if e
    (if (setq n (ms-yb-make e sc T))
      (progn
        (if drawn (entdel e))             ; a picked polyline is kept, as the kerb is for the double yellows
        (princ (strcat "\nYellow box: boundary and " (itoa (car n)) " diagonals at " (rtos (cadr n) 2 1) " m."))))
    (princ "\nNo outline drawn."))
  (oldback)
  (princ)
)

(defun c:MYellowBars (/ sc e1 e2 p3 ang wd n d0 g1 g2 i d g a b off)
  (oldstuff) (T_Lines)
  (setq sc (ReturnScale))
  (setq e1 (getpoint "\nEnter the nearside edge at the give way line: "))
  (if e1 (setq e2 (getpoint e1 "\nEnter the offside edge (or edge line) at the give way line: ")))
  (if e2 (setq p3 (getpoint e1 "\nEnter a point back along the approach, away from the roundabout: ")))
  (if p3
    (progn
      (setq e1 (ms-2d e1) e2 (ms-2d e2) ang (angle e1 (ms-2d p3)) wd (distance e1 e2))
      (initget 6)
      (setq n (getint (strcat "\nNumber of bars <" (itoa (if *ms-yb* (car *ms-yb*) 45)) ">: ")))
      (setq n (if n n (if *ms-yb* (car *ms-yb*) 45)))
      (initget 4)
      (setq d0 (getreal (strcat "\nDistance from the give way line to the first bar in metres <"
                                (rtos (if *ms-yb* (cadr *ms-yb*) 50.0) 2 1) ">: ")))
      (if (null d0) (setq d0 (if *ms-yb* (cadr *ms-yb*) 50.0)))
      (initget 6)
      (setq g1 (getreal (strcat "\nGap between bars nearest the roundabout in metres"
                                (if *ms-yb* (strcat " <" (rtos (caddr *ms-yb*) 2 2) ">") "") ": ")))
      (if (null g1) (setq g1 (if *ms-yb* (caddr *ms-yb*))))
      (initget 6)
      (setq g2 (getreal (strcat "\nGap between bars furthest from the roundabout in metres"
                                (if *ms-yb* (strcat " <" (rtos (cadddr *ms-yb*) 2 2) ">") "") ": ")))
      (if (null g2) (setq g2 (if *ms-yb* (cadddr *ms-yb*))))
      (if (and g1 g2)
        (progn
          (setq *ms-yb* (list n d0 g1 g2))
          (setvar "osmode" 0)
          (setq off (* 0.15 sc) i 0 d (* d0 sc))
          (while (< i n)
            (setq a (polar (polar e1 ang d) (angle e1 e2) off)
                  b (polar (polar e2 ang d) (angle e2 e1) off))
            (ms-hatch-line a b (* 0.6 sc))
            (command "_.chprop" (entlast) "" "_C" (itoa (ReturnYellowColour)) "")
            (setq g (if (> n 1) (+ g1 (* (- g2 g1) (/ (float i) (- n 1)))) g1)
                  d (+ d (* g sc)) i (1+ i)))
          (princ (strcat "\n" (itoa n) " yellow bars drawn."))))))
  (oldback)
  (princ)
)

;;; Double and single yellow lines
;; offset an entity to the side of pt; returns the new entity or nil
(defun ms-offset (e d pt / prev-ent)
  (setq prev-ent (entlast))
  (command "_.offset" d e pt "")
  (if (not (eq prev-ent (entlast))) (entlast))
)

;; polyline copy of a LINE (so it can take a width); erases the LINE
(defun ms-as-pline (e / pts)
  (if (= (cdr (assoc 0 (entget e))) "LINE")
    (progn (setq pts (ms-pline-pts e))
           (command "_.erase" e "")
           (ms-pline pts 0 nil))
    e)
)

;; col: the colour number of the lines (yellow lines colour, or red lines colour for red routes)
(defun ms-yellow-c (double col / es kerb drawn spt1 l1 l2 l3 l4 s1 s2 s3 s4 ang scale z b)
  (oldstuff)
  (T_lines)
  (setvar "celtype" "Continuous")
  (setvar "cecolor" (itoa col))
  (setvar "osmode" 0)                      ; as the original: no snaps in this command
  (setq scale (ReturnScale))
  (setq b T)
  (while b
    (setq es (entsel "\nSelect kerb line or <Enter> to draw: "))
    (cond ((null es) (setq b nil))
          ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE"))
           (setq kerb (car es) b nil))
          (T (princ "\nThe kerb must be a polyline or a line."))))
  (if (not kerb)
    (progn
      (setq z nil kerb (entlast))
      (vl-cmdf "_.pline")
      (while (not (zerop (getvar "cmdactive")))
        (princ "\nDraw kerb edge [Arc/Halfwidth/Length/Undo]: ")
        (vl-cmdf pause)
        (if (not z) (progn (setq z T) (vl-cmdf "w" 0 0))))
      (if (eq kerb (entlast)) (setq kerb nil) (setq kerb (entlast) drawn T))))
  (if kerb (setq spt1 (getpoint "\nShow carriageway: ")))
  (cond
    ((null spt1) nil)
    ((not (and (setq l1 (ms-offset kerb (* scale 0.25) spt1))
               (setq l2 (ms-offset kerb (* scale 0.45) spt1))))
     (princ "\nCould not offset the kerb line. Pick a point clear of the kerb on the carriageway side."))
    (T
     (setq l1 (ms-as-pline l1) l2 (ms-as-pline l2))
     (setq s1 (ms-start-point l1) s2 (ms-start-point l2) s3 (ms-end-point l1) s4 (ms-end-point l2))
     (setq ang (angle s1 s2))
     (setq s1 (polar s1 (- ang pi) (* scale 0.15)))
     (setq s2 (polar s2 ang (* scale (if double 0.05 -0.05))))
     (setq l3 (ms-pline (list s1 s2) 0 nil))
     (setq ang (angle s3 s4))
     (setq s3 (polar s3 (- ang pi) (* scale 0.15)))
     (setq s4 (polar s4 ang (* scale (if double 0.05 -0.05))))
     (setq l4 (ms-pline (list s3 s4) 0 nil))
     (if drawn (command "_.erase" kerb ""))
     (if (not double) (progn (command "_.erase" l2 "") (setq l2 nil)))
     (foreach e (vl-remove-if (quote null) (list l1 l2 l3 l4))
       (ms-pl-width e (* 0.1 scale))
       (command "_.chprop" e "" "_C" (itoa col) "_LA" Lines_Layer "_LT" "Continuous" ""))))
  (oldback)
)
(defun ms-yellow (double) (ms-yellow-c double (ReturnYellowColour)))
(defun c:Mdyw () (ms-yellow T))
(defun c:Msyw () (ms-yellow nil))
;; double red lines (red route): drawn as the double yellow lines, in the red lines colour
(defun c:Mdrl () (ms-yellow-c T (ReturnRedColour)))

;;; ==========================================================================
;;;  Bus stop clearway (TSRGD 2016 Schedule 7 Part 4 item 9, diagram 1025.1),
;;;  yellow:
;;;    a continuous line 200 wide along the edge of the carriageway;
;;;    a broken outer line 100 wide, 1000 marks and 1000 gaps;
;;;    broken end lines 100 wide across the bay, 1000 marks with gaps of
;;;    1250 at most, meeting the outer line in a corner 1000 each way;
;;;    BUS STOP in 1600 letters reading out from the kerb, the words 1000
;;;    apart and at least 100 clear of the outer line.
;;;  The width and length are not fixed: bays are usually 3 m wide (2.7 m on a
;;;  narrow road). STOP may read STAND (Part 5 paragraph 9); the continuous
;;;  line is red on a red route where taxis may not stop (paragraph 12).
;;; ==========================================================================
(defun ms-bs-colour (red) (if red (ReturnRedColour) (ReturnYellowColour)))
;; a line of width w through pts in colour col, on the current (lining) layer
(defun ms-bs-pl (pts w col / e)
  (setvar "cecolor" (itoa col))
  (setvar "celtype" "Continuous")
  (setq e (ms-pline pts w nil))
  (setvar "cecolor" "BYLAYER")
  e)
;; paths are lists of points: the length, the point at distance d, and the
;; part from distance a to b
(defun ms-bs-len (pts / l)
  (setq l 0.0)
  (mapcar '(lambda (a b) (setq l (+ l (distance a b)))) pts (cdr pts))
  l)
(defun ms-bs-at (pts d / a b l out)
  (while (and (cdr pts) (null out))
    (setq a (car pts) b (cadr pts) l (distance a b))
    (if (or (<= d l) (null (cddr pts)))
      (setq out (polar a (angle a b) (max 0.0 (min d l))))
      (setq d (- d l) pts (cdr pts))))
  (if out out (car pts)))
(defun ms-bs-sub (pts a b / all out d p q)
  (setq all pts out (list (ms-bs-at pts a)) d 0.0)
  (while (cdr pts)
    (setq p (car pts) q (cadr pts) d (+ d (distance p q)))
    (if (and (> d (+ a 1e-6)) (< d (- b 1e-6))) (setq out (cons q out)))
    (setq pts (cdr pts)))
  (reverse (cons (ms-bs-at all b) out)))
;; a broken line along pts: a mark of lead at each end (the corners), then
;; 1000 marks with gaps as near 1000 as fit
(defun ms-bs-broken (pts lead w col / sc len r n g d)
  (setq sc *bs-sc* len (ms-bs-len pts))
  (if (<= len (* 2.0 lead))
    (ms-bs-pl pts w col)
    (progn
      (ms-bs-pl (ms-bs-sub pts 0.0 lead) w col)
      (ms-bs-pl (ms-bs-sub pts (- len lead) len) w col)
      (setq r (- len (* 2.0 lead))
            n (max 0 (fix (+ (/ (- r sc) (* 2.0 sc)) 0.5)))
            g (/ (- r (* n sc)) (+ n 1.0))
            d (+ lead g))
      (repeat n
        (ms-bs-pl (ms-bs-sub pts d (+ d sc)) w col)
        (setq d (+ d sc g))))))
;; an end line from k (the inside edge of the kerb line) to o (the outer
;; corner): 1000 marks at each end, and between them as few 1000 marks as
;; keep the gaps to 1250 at most
(defun ms-bs-endline (k o w col / sc tl n g a d)
  (setq sc *bs-sc* tl (distance k o) a (angle k o))
  (if (<= tl (* 2.0 sc))
    (ms-bs-pl (list k o) w col)
    (progn
      (setq n (max 0 (fix (+ 0.999 (/ (- tl (* 3.25 sc)) (* 2.25 sc)))))
            g (/ (- tl (* (+ 2 n) sc)) (+ n 1.0))
            d 0.0)
      (repeat (+ n 2)
        (ms-bs-pl (list (polar k a d) (polar k a (+ d sc))) w col)
        (setq d (+ d sc g))))))
;; the legend block (Mbusstop, made by Tools/make_markings.py): at kerb
;; point k, out along nv, in a bay wd wide from the kerb. It is centred
;; between the kerb line and the outer line, and narrowed across the bay when
;; the words (2.0 m long, STAND 2.54 m) do not fit with 100 clear of each line
(defun ms-bs-legend (k nv wd word col / sc e d room f)
  (setq sc *bs-sc*
        room (- wd (* 0.5 sc))
        f (min 1.0 (/ room (* sc (if (= word "STAND") 2.54 2.0)))))
  (setq e (ms-insert-at "T_Lines" "Mbusstop" (if (= word "STAND") "Stand" "Stop")
                        (polar k nv (/ (+ (* 0.2 sc) (- wd (* 0.1 sc))) 2.0)) sc (ms-deg (- nv (/ pi 2))) nil))
  (setq d (entget e))
  (entmod (subst (cons 42 (* sc f)) (assoc 42 d) d))
  (entupd e)
  (command "_.chprop" e "" "_C" (itoa col) "")
  e)

;; --- the parts, drawn by points -------------------------------------------
(defun c:MBusKerbLine (/ red p pts)
  (oldstuff) (T_Lines)
  (initget "Yellow Red")
  (setq red (= (getkword "\nColour [Yellow/Red (red route, no taxis)] <Yellow>: ") "Red"))
  (setq p (getpoint "\nEnter the start of the line along the kerb: "))
  (if p (setq pts (list (ms-2d p))))
  (while (and p (setq p (getpoint p "\nEnter the next point <Enter to finish>: ")))
    (setq pts (append pts (list (ms-2d p)))))
  (if (cdr pts)
    (progn (setvar "osmode" 0) (ms-bs-pl pts (* 0.2 (ReturnScale)) (ms-bs-colour red))))
  (oldback)
  (princ))
(defun c:MBusOuterLine () (ms-lining-w "1-1" '("100") (itoa (ReturnYellowColour))))
(defun c:MBusEndLine (/ sc k o b a col c)
  (oldstuff) (T_Lines)
  (setq sc (ReturnScale) *bs-sc* sc col (ReturnYellowColour))
  (setq k (getpoint "\nEnter the end of the line at the kerb: "))
  (if k (setq o (getpoint k "\nEnter the outer corner of the bay: ")))
  (if o (setq b (getpoint o "\nEnter a point along the outer line, into the bay: ")))
  (if b
    (progn
      (setvar "osmode" 0)
      (setq k (ms-2d k) o (ms-2d o) b (ms-2d b) a (angle k o))
      (if (> (distance k o) (* 0.3 sc))
        (progn
          (ms-bs-endline (polar k a (* 0.2 sc)) o (* 0.1 sc) col)
          ;; the corner: 1000 along the outer line, on its inside edge
          (setq c (polar o (+ a pi) (* 0.05 sc)))
          (ms-bs-pl (list c (polar c (angle o b) sc)) (* 0.1 sc) col))
        (princ "\nPick the outer corner further from the kerb."))))
  (oldback)
  (princ))
(defun c:MBusLegend (/ sc word k o nv)
  (oldstuff) (T_Lines)
  (setq sc (ReturnScale) *bs-sc* sc)
  (initget "Stop Stand")
  (setq word (if (= (getkword "\nLegend [Stop/Stand] <Stop>: ") "Stand") "STAND" "STOP"))
  (setq k (getpoint "\nEnter the middle of the legend at the kerb: "))
  (if k (setq o (getpoint k "\nEnter the outer line of the bay opposite: ")))
  (if o
    (progn
      (setvar "osmode" 0)
      (setq k (ms-2d k) o (ms-2d o) nv (angle k o))
      (if (< (distance k o) (* 1.5 sc))
        (princ "\nThe bay is too narrow for the legend.")
        (ms-bs-legend k nv (distance k o) word (ReturnYellowColour)))))
  (oldback)
  (princ))

;; --- the whole bus stop, along a kerb ---------------------------------------
;; the kerb point at distance c along the kerb, o out into the carriageway:
;; (point angle-out angle-along)
(defun ms-bs-kp (c o / u q a n)
  (setq u (ms-al-param *bs-segs* (max 0.0 (min c *bs-tot*))))
  (if (null u) (setq u (float (length *bs-segs*))))
  (setq q (ms-lt-at *bs-segs* u) a (ms-lt-dirat *bs-segs* u) n (+ a (* *bs-side* (/ pi 2))))
  (list (polar q n o) n a))
;; drop points in line with their neighbours
(defun ms-bs-simplify (pts / out a b c)
  (setq out (list (car pts)))
  (while (cddr pts)
    (setq a (car out) b (cadr pts) c (caddr pts))
    (if (> (abs (- (* (- (car b) (car a)) (- (cadr c) (cadr a))) (* (- (cadr b) (cadr a)) (- (car c) (car a)))))
           (* 1e-5 (distance a c) (distance a c)))
      (setq out (cons b out)))
    (setq pts (cdr pts)))
  (reverse (cons (last pts) out)))
;; the kerb from c1 to c2, o out, every 0.5 m (straight runs kept as one)
(defun ms-bs-path (c1 c2 o / n i out)
  (setq n (max 1 (fix (+ 0.5 (/ (- c2 c1) (* 0.5 *bs-sc*))))) i 0)
  (repeat (1+ n)
    (setq out (cons (car (ms-bs-kp (+ c1 (* (- c2 c1) (/ i (float n)))) o)) out) i (1+ i)))
  (ms-bs-simplify (reverse out)))
(defun ms-bs-draw (c1 c2 wd word red / sc col a)
  (setq sc *bs-sc* col (ReturnYellowColour))
  (ms-bs-pl (ms-bs-path c1 c2 (* 0.1 sc)) (* 0.2 sc) (ms-bs-colour red))
  (ms-bs-broken (ms-bs-path c1 c2 (- wd (* 0.05 sc))) sc (* 0.1 sc) col)
  (foreach c (list (+ c1 (* 0.05 sc)) (- c2 (* 0.05 sc)))
    (ms-bs-endline (car (ms-bs-kp c (* 0.2 sc))) (car (ms-bs-kp c wd)) (* 0.1 sc) col))
  ;; the legend in the middle, square to the kerb there
  (setq a (ms-bs-kp (/ (+ c1 c2) 2.0) 0.0))
  (ms-bs-legend (car a) (cadr a) wd word col))
(defun c:MSBusStop (/ sc es kerb drawn z p1 p2 pf u1 u2 c1 c2 pr q tg wd k word red len)
  (oldstuff) (ms-kerb-snaps) (T_Lines)
  (setq sc (ReturnScale) *bs-sc* sc)
  (setq z T)
  (while z
    (setq es (entsel "\nSelect the kerb at the bus stop or <Enter> to draw it: "))
    (cond ((null es) (setq z nil))
          ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE" "ARC")) (setq kerb (car es) z nil))
          (T (princ "\nThe kerb must be a polyline, a line or an arc."))))
  (if (not kerb)
    (progn
      (setq z nil kerb (entlast))
      (vl-cmdf "_.pline")
      (while (not (zerop (getvar "cmdactive")))
        (princ "\nDraw the kerb [Arc/Halfwidth/Length/Undo]: ")
        (vl-cmdf pause)
        (if (not z) (progn (setq z T) (vl-cmdf "w" 0 0))))
      (if (eq kerb (entlast)) (setq kerb nil) (setq kerb (entlast) drawn T))))
  (if kerb
    (progn
      (setq *bs-segs* (ms-al-segs kerb) *bs-tot* (ms-al-chain *bs-segs* (float (length *bs-segs*))))
      (setq p1 (getpoint "\nPick one end of the bus stop on the kerb: "))))
  (if p1 (setq p2 (getpoint p1 "\nPick the other end of the bus stop: ")))
  (if p2 (setq pf (getpoint p2 "\nPick a point in the carriageway beside the bus stop: ")))
  (if pf
    (progn
      (initget 6)
      (setq wd (getdist (strcat "\nWidth of the bay from the kerb <" (rtos (if *ms-bs-w* *ms-bs-w* 3.0) 2 1) ">: ")))
      (if wd (setq *ms-bs-w* (/ wd sc)))
      (setq wd (* (if *ms-bs-w* *ms-bs-w* 3.0) sc))
      (initget "Stop Stand")
      (setq k (getkword (strcat "\nLegend [Stop/Stand] <" (if (= *ms-bs-word* "STAND") "Stand" "Stop") ">: ")))
      (if k (setq *ms-bs-word* (strcase k)))
      (setq word (if (= *ms-bs-word* "STAND") "STAND" "STOP"))
      (initget "Yes No")
      (setq red (= (getkword "\nRed route where taxis may not stop: continuous line red [Yes/No] <No>: ") "Yes"))
      (setq u1 (car (ms-lt-param *bs-segs* (ms-2d p1))) u2 (car (ms-lt-param *bs-segs* (ms-2d p2)))
            c1 (min (ms-al-chain *bs-segs* u1) (ms-al-chain *bs-segs* u2))
            c2 (max (ms-al-chain *bs-segs* u1) (ms-al-chain *bs-segs* u2))
            pr (ms-lt-param *bs-segs* (ms-2d pf))
            q (ms-lt-at *bs-segs* (car pr)) tg (ms-lt-dirat *bs-segs* (car pr))
            *bs-side* (if (> (- (* (cos tg) (- (cadr pf) (cadr q))) (* (sin tg) (- (car pf) (car q)))) 0) 1.0 -1.0)
            len (- c2 c1))
      (cond
        ((< len (* 6.0 sc)) (princ "\nA bus stop needs at least 6 m along the kerb for its corners and legend."))
        ((or (< wd (* 2.0 sc)) (> wd (* 5.0 sc))) (princ "\nThe bay should be 2 to 5 m wide (usually 3 m, or 2.7 m on a narrow road)."))
        (T
         (setvar "osmode" 0)
         (ms-bs-draw c1 c2 wd word red)
         (princ (strcat "\nBus stop (diagram 1025.1): " (rtos (/ len sc) 2 1) " m along the kerb, "
                        (rtos (/ wd sc) 2 1) " m wide, BUS " word "."))))))
  (if drawn (entdel kerb))
  (setq *bs-segs* nil)
  (oldback)
  (princ))


;;; Trim Lines: cut double and single yellow lines and double red lines back
;;; to a point, or cut a gap in them, and put an end bar on each new end, as
;;; the ends that Mdyw, Msyw and Mdrl draw. Works on straight and curved lines.
;; the segments of a polyline: ((a b bulge) ...)
(defun ms-lt-segs (e / vs v)
  (foreach x (entget e)
    (cond ((= (car x) 10) (setq vs (cons (list (list (cadr x) (caddr x)) 0.0) vs)))
          ((and (= (car x) 42) vs) (setq vs (cons (list (car (car vs)) (cdr x)) (cdr vs))))))
  (setq vs (reverse vs) v nil)
  (while (cdr vs)
    (setq v (cons (list (car (car vs)) (car (cadr vs)) (cadr (car vs))) v) vs (cdr vs)))
  (reverse v))
;; arc of a segment: (centre radius start-angle sweep), nil when straight
(defun ms-lt-arc (s / a b g th c r)
  (setq a (car s) b (cadr s) g (caddr s))
  (if (> (abs g) 1e-9)
    (progn
      (setq th (* 4.0 (atan g)) c (distance a b) r (/ c (* 2.0 (sin (/ th 2.0))))
            c (polar a (+ (angle a b) (/ pi 2.0) (- (/ th 2.0))) r))
      (list c (abs r) (angle c a) th))))
(defun ms-lt-pt (s f / k)
  (if (setq k (ms-lt-arc s))
    (polar (car k) (+ (caddr k) (* f (cadddr k))) (cadr k))
    (polar (car s) (angle (car s) (cadr s)) (* f (distance (car s) (cadr s))))))
;; direction of travel at fraction f of a segment
(defun ms-lt-dir (s f / k)
  (if (setq k (ms-lt-arc s))
    (+ (caddr k) (* f (cadddr k)) (if (> (cadddr k) 0) (/ pi 2.0) (/ pi -2.0)))
    (angle (car s) (cadr s))))
;; the fraction of a segment nearest to p
(defun ms-lt-frac (s p / k d l)
  (if (setq k (ms-lt-arc s))
    (progn
      (setq d (- (angle (car k) p) (caddr k)))
      (if (> (cadddr k) 0)
        (while (< d 0) (setq d (+ d (* 2 pi))))
        (while (> d 0) (setq d (- d (* 2 pi)))))
      (setq d (/ d (cadddr k)))
      (if (> d 1.0)       ; past the end of the arc: whichever end is nearer
        (if (< (distance p (car s)) (distance p (cadr s))) 0.0 1.0)
        d))
    (progn
      (setq l (distance (car s) (cadr s)))
      (if (< l 1e-9) 0.0
        (max 0.0 (min 1.0 (/ (+ (* (- (car p) (car (car s))) (- (car (cadr s)) (car (car s))))
                                (* (- (cadr p) (cadr (car s))) (- (cadr (cadr s)) (cadr (car s)))))
                             (* l l))))))))
;; the place on a polyline nearest to p, as a parameter: segment number + fraction
(defun ms-lt-param (segs p / i best bd f d)
  (setq i 0 bd 1e99)
  (foreach s segs
    (setq f (ms-lt-frac s p) d (distance p (ms-lt-pt s f)))
    (if (< d bd) (setq bd d best (+ i f)))
    (setq i (1+ i)))
  (list best bd))
(defun ms-lt-at (segs u / i)
  (setq i (min (fix u) (1- (length segs))))
  (ms-lt-pt (nth i segs) (- u i)))
(defun ms-lt-dirat (segs u / i)
  (setq i (min (fix u) (1- (length segs))))
  (ms-lt-dir (nth i segs) (- u i)))
;; the vertices ((pt bulge) ...) of the part of a polyline from u to v (u < v)
(defun ms-lt-part (segs u v / i iu iv f1 f2 s k out)
  (setq iu (min (fix u) (1- (length segs))) iv (min (fix v) (1- (length segs))))
  (if (and (> iv iu) (< (- v iv) 1e-9)) (setq iv (1- iv)))
  (setq i iu)
  (while (<= i iv)
    (setq s (nth i segs) f1 (if (= i iu) (- u iu) 0.0) f2 (if (= i iv) (- v iv) 1.0)
          k (ms-lt-arc s)
          out (cons (list (ms-lt-pt s f1) (if k (/ (sin (/ (* (- f2 f1) (cadddr k)) 4.0)) (cos (/ (* (- f2 f1) (cadddr k)) 4.0))) 0.0)) out)
          i (1+ i)))
  (reverse (cons (list (ms-lt-at segs v) 0.0) out)))
;; a new polyline like e (layer, colour, line type, width) through vertices vs
(defun ms-lt-make (e vs / d)
  (setq d (entget e))
  (entmake (append (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (assoc 8 d))
                   (if (assoc 62 d) (list (assoc 62 d)))
                   (if (assoc 6 d) (list (assoc 6 d)))
                   (list '(100 . "AcDbPolyline") (cons 90 (length vs)) '(70 . 0)
                         (cons 43 (if (assoc 43 d) (cdr (assoc 43 d)) 0.0)))
                   (apply 'append (mapcar (function (lambda (v) (list (list 10 (car (car v)) (cadr (car v))) (cons 42 (cadr v))))) vs))))
  (entlast))
;; the yellow and red lines near p: ((ename segs param distance) ...), nearest first
(defun ms-lt-near (p / sc ss i e d cols segs pr out)
  (setq sc (ms-scale) cols (list (ReturnYellowColour) (ReturnRedColour)) i 0
        ss (ssget "_C" (list (- (car p) (* 0.6 sc)) (- (cadr p) (* 0.6 sc)))
                       (list (+ (car p) (* 0.6 sc)) (+ (cadr p) (* 0.6 sc)))
                  (list '(0 . "LWPOLYLINE") (cons 8 (ReturnLiningLayer)))))
  (while (and ss (< i (sslength ss)))
    (setq e (ssname ss i) d (entget e) i (1+ i) segs (ms-lt-segs e))
    (if (and segs (member (cdr (assoc 62 d)) cols)
             (not (ms-lt-isbar e)))
      (progn (setq pr (ms-lt-param segs p))
             (if (<= (cadr pr) (* 0.4 sc)) (setq out (cons (list e segs (car pr) (cadr pr)) out))))))
  (vl-sort out (function (lambda (a b) (< (cadddr a) (cadddr b))))))
;; an end bar: a short straight polyline of two points
(defun ms-lt-isbar (e / segs)
  (setq segs (ms-lt-segs e))
  (and (= (length segs) 1) (< (abs (caddr (car segs))) 1e-9)
       (< (distance (car (car segs)) (cadr (car segs))) (* 0.6 (ms-scale)))))
;; the end bars on the line layer touching point p
(defun ms-lt-bars-at (p / sc ss i e out s)
  (setq sc (ms-scale) i 0
        ss (ssget "_C" (list (- (car p) (* 0.2 sc)) (- (cadr p) (* 0.2 sc)))
                       (list (+ (car p) (* 0.2 sc)) (+ (cadr p) (* 0.2 sc)))
                  (list '(0 . "LWPOLYLINE") (cons 8 (ReturnLiningLayer)))))
  (while (and ss (< i (sslength ss)))
    (setq e (ssname ss i) i (1+ i))
    (if (ms-lt-isbar e)
      (progn (setq s (car (ms-lt-segs e)))
             (if (< (distance p (ms-lt-pt s (ms-lt-frac s p))) (* 0.06 sc)) (setq out (cons e out))))))
  out)
;; which of the two lines of a double is on the kerb side: the end bar runs
;; 0.15 m past the kerb-side line and 0.05 m past the other. Found from the
;; bar at an existing end; nil when there is none.
(defun ms-lt-kerbside (a b / ea eb bars v1 v2 da db)
  (foreach w (list 0 1)
    (setq ea (if (= w 0) (car (car (cadr a))) (cadr (last (cadr a))))
          eb (car (vl-sort (list (car (car (cadr b))) (cadr (last (cadr b))))
                           (function (lambda (x y) (< (distance x ea) (distance y ea)))))))
    (if (and (not da) (setq bars (ms-lt-bars-at ea)))
      (progn (setq v1 (car (car (ms-lt-segs (car bars)))) v2 (cadr (car (ms-lt-segs (car bars))))
                   da (min (distance ea v1) (distance ea v2)) db (min (distance eb v1) (distance eb v2))))))
  (cond ((null da) nil) ((> da db) a) (T b)))
;; put an end bar across new ends. ends: ((point direction) ...), one per
;; line; k: the index of the kerb-side line of a double, or nil; tmpl: a line
;; to copy the layer, colour and width from
(defun ms-lt-bar (ends k tmpl / sc p1 p2 n in out)
  (setq sc (ms-scale))
  (if (= (length ends) 1)
    (setq n (+ (cadr (car ends)) (/ pi 2.0))
          p1 (polar (car (car ends)) n (* 0.15 sc)) p2 (polar (car (car ends)) (+ n pi) (* 0.15 sc)))
    (progn
      (setq in (car (nth (if k k 0) ends)) out (car (nth (if (= k 1) 0 1) ends)) n (angle out in))
      (if k
        (setq p1 (polar in n (* 0.15 sc)) p2 (polar out (+ n pi) (* 0.05 sc)))
        (setq p1 (polar in n (* 0.1 sc)) p2 (polar out (+ n pi) (* 0.1 sc))))))
  (ms-lt-make tmpl (list (list p1 0.0) (list p2 0.0))))

(defun c:MSLineTrim (/ sc p q k lines two kidx ends ends2 u v d e segs done parts tmpl dir new)
  (oldstuff)
  (setvar "osmode" 0)
  (setq sc (ms-scale))
  (while (not done)
    (initget "Gap")
    (setq p (getpoint "\nPick the lines where they are to end, or [Gap] to cut a gap <done>: ") q nil)
    (cond
      ((null p) (setq done T))
      (T
       (if (= p "Gap")
         (progn (setq k "Gap" p (getpoint "\nStart of the gap, on the lines: "))
                (if p (setq q (getpoint p "\nEnd of the gap, along the same lines: "))))
         (setq k "End" q (getpoint p "\nPick a point on the part to remove: ")))
       (setq lines (if (and p q) (ms-lt-near (ms-2d p))))
       (cond
         ((not (and p q)))
         ((null lines) (princ "\nNo yellow or red lines there: pick on or between the lines."))
         (T
          ;; a double line: the nearest two, if they run side by side
          (setq two (if (and (cadr lines) (< (+ (cadddr (car lines)) (cadddr (cadr lines))) (* 0.45 sc)))
                      (list (car lines) (cadr lines)) (list (car lines)))
                d (if (cadr two) (ms-lt-kerbside (car two) (cadr two)))
                kidx (if d (vl-position d two))
                ends nil ends2 nil tmpl nil)
          (foreach ln two
            (setq e (car ln) segs (cadr ln) u (caddr ln) v (car (ms-lt-param segs (ms-2d q))))
            (if (= k "End")
              (progn
                ;; is q ahead of the cut, along the line? then the end goes
                (setq dir (ms-lt-dirat segs u)
                      d (+ (* (cos dir) (- (car q) (car (ms-lt-at segs u)))) (* (sin dir) (- (cadr q) (cadr (ms-lt-at segs u))))))
                (foreach b (ms-lt-bars-at (if (> d 0) (cadr (last segs)) (car (car segs)))) (entdel b))
                (setq parts (list (if (> d 0) (ms-lt-part segs 0.0 u) (ms-lt-part segs u (float (length segs))))))
                (setq ends (cons (list (ms-lt-at segs u) dir) ends)))
              (progn
                (if (> u v) (setq d u u v v d))
                (setq parts (list (ms-lt-part segs 0.0 u) (ms-lt-part segs v (float (length segs))))
                      ends (cons (list (ms-lt-at segs u) (ms-lt-dirat segs u)) ends)
                      ends2 (cons (list (ms-lt-at segs v) (ms-lt-dirat segs v)) ends2))))
            (foreach pt parts
              (if (and (cdr pt) (> (distance (car (car pt)) (car (last pt))) 1e-6))
                (progn (setq new (ms-lt-make e pt)) (if (not tmpl) (setq tmpl new)))))
            (if (not tmpl) (setq tmpl e))
            (if (not (eq tmpl e)) (entdel e)))
          (setq ends (reverse ends) ends2 (reverse ends2))
          (ms-lt-bar ends kidx tmpl)
          (if ends2 (ms-lt-bar ends2 kidx tmpl))
          (if (eq tmpl (car (car two))) (entdel tmpl))
          (princ (strcat "\n" (if (cadr two) "Double" "Single") " line "
                         (if (= k "End") "cut back" "cut") ", with end bars.")))))))
  (oldback))

;;; Pedestrian crossing (studs, stop lines and zig-zags)
(defun c:Mpel (/ scale spt1 spt2 ang dist spt3 spt5 spt6 spt7 spt8 e)
  (oldstuff)
  (T_Lines)
  (T_Ltype "studs")
  (T_Ltype "Stp2")
  (setq scale (ReturnScale))
  (setq spt1 (getpoint "\nEnter first point: "))
  (if spt1 (setq spt2 (getpoint spt1 "\nEnter second point: ")))
  (if spt2
    (progn
      (setvar "osmode" 0)
      (setq ang (angle spt1 spt2) dist (distance spt1 spt2))
      (setvar "celtype" "studs")
      (ms-studs spt1 spt2 scale)
      (setq spt3 (polar spt1 (+ ang (/ pi 2.0)) (* 3 scale)))
      (ms-studs spt3 (polar spt3 ang dist) scale)
      (setvar "celtype" "Stp2")
      (setq spt5 (polar spt1 (- ang (/ pi 2.0)) (* 3 scale)))
      (setq spt6 (polar spt5 ang (* dist 0.5)))
      (ms-plinegen (ms-pline (list spt5 spt6) (* 0.2 scale) nil))
      (setq spt8 (polar spt6 (+ ang (/ pi 2.0)) (* 9 scale)))
      (setq spt7 (polar spt8 ang (* dist 0.5)))
      (ms-plinegen (ms-pline (list spt7 spt8) (* 0.2 scale) nil))
      (setvar "celtype" "Continuous")
      (setq *ms-zz* nil)
      (ms-fc-zig spt1 ang (* 0.2 scale) 1.0 (* -3.1 scale) -1.0 8)
      (ms-fc-term spt1 ang (* 0.2 scale) 1.0 (* -1.0 scale (+ 3.1 (* 8 2.129) 0.25)))
      (ms-zz-done spt5)
    )
  )
  (oldback)
)

;;; Give way lines (MGiveWay in the DLL)
(defun ms-giveway (dual / scale s e len newlen ang off w e1 e2)
  (setq scale (ms-scale))
  (T_Lines)
  (ms-load-ltype "Giveway")
  (setq s (getpoint "\nEnter the start of the Give Way at the centre line: "))
  (if s (setq e (getpoint s "\nEnter the end of the Give Way: ")))
  (if e
    (progn
      (setq s (ms-2d s) e (ms-2d e))
      (setq len (distance s e))
      (setq newlen (+ (* (fix (/ len (* 0.9 scale))) (* 0.9 scale)) (* 0.6 scale)))
      (setq e (ms-between s e newlen))
      (setq w (* (if dual 0.2 0.1) scale))
      (setvar "celtype" "Giveway")
      (setq e1 (ms-pline (list s e) w nil))
      (ms-plinegen e1)
      (command "_.chprop" e1 "" "_S" scale "")
      (if dual
        (progn
          (setq ang (+ (angle s e) (/ pi 2.0)) off (* 0.5 scale))
          (setq e2 (ms-pline (list (polar s ang off) (polar e ang off)) w nil))
          (ms-plinegen e2)
          (command "_.chprop" e2 "" "_S" scale "")))
    )
  )
)

(defun c:MGiveWay (/ k)
  (oldstuff)
  (initget "Dual Single")
  (setq k (getkword "\nEnter [Dual/Single] <Dual>: "))
  (ms-giveway (/= k "Single"))
  (oldback)
)

;;; Hatching (MSHatch / MSHatchP in the DLL)
(defun ms-draw-lining (lt msg start w / pts p)
  (T_Lines)
  (if lt (ms-load-ltype lt))
  (if start
    (setq p (getpoint start msg) pts (if p (list start p)))
    (setq p (getpoint msg) pts (if p (list p))))
  (while (and p (setq p (getpoint p "\nEnter the next point of the line <Enter to finish>: ")))
    (setq pts (append pts (list p))))
  (if (> (length pts) 1)
    (progn
      (setvar "celtype" (if lt lt "Continuous"))
      (setq p (ms-pline (mapcar 'ms-2d pts) w nil))
      (ms-plinegen p)
      (command "_.chprop" p "" "_S" (ms-scale) "")
      (setvar "celtype" "Continuous")
      (list p (mapcar 'ms-2d pts)))
  )
)

(defun ms-hatch-pline (pts w)
  ;; a stripe of several points (a chevron), made directly like ms-hatch-line
  (setvar "celtype" "Continuous")
  (entmake (append (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 (getvar "clayer"))
                         '(100 . "AcDbPolyline") (cons 90 (length pts)) '(70 . 0) (cons 43 w))
                   (mapcar '(lambda (q) (cons 10 (ms-2d q))) pts)))
  (entlast)
)

(defun ms-hatch-line (a b w / e)
  ;; made directly rather than with the PLINE command: much quicker for many stripes
  (setvar "celtype" "Continuous")
  (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 (getvar "clayer"))
                 '(100 . "AcDbPolyline") '(90 . 2) '(70 . 0) (cons 43 w)
                 (cons 10 (ms-2d a)) (cons 10 (ms-2d b))))
  (entlast)
)

;; ---------------------------------------------------------------------------
;; Diagram 1040 (TSRGD 2016 Schedule 11 Part 4 item 23): hatched area that
;; traffic should not enter unless safe. Two alternative types:
;;   Parallel - two broken boundary lines a constant 800 to 8000 mm apart
;;   Tapered  - the boundary lines start together at a nose and diverge
;; Boundary lines: mark 4000/gap 2000 (4-2) or mark 6000/gap 3000 (6-3).
;; Parallel diagonal stripes at 45 degrees to the middle of the area (smoothed
;; into one straight line), 150 or 200 wide
;; (HatchingWidth), 3000 or 2000 apart (HatchingSpacing), stopping 400 min
;; short of the boundary lines (HatchingOffset). A stripe is only drawn where
;; at least 100 mm of it fits, so the narrow end of a taper is left clear.
;; ---------------------------------------------------------------------------

;; segments of a point list: ((a b start-station) ...)
(defun ms-segs (pts / out acc)
  (setq acc 0.0)
  (while (cdr pts)
    (setq out (cons (list (car pts) (cadr pts) acc) out)
          acc (+ acc (distance (car pts) (cadr pts)))
          pts (cdr pts)))
  (reverse out))

(defun ms-len (pts / l) (setq l 0.0)
  (while (cdr pts) (setq l (+ l (distance (car pts) (cadr pts))) pts (cdr pts))) l)

;; point and direction at a distance along a point list: (pt ang)
(defun ms-at-station (segs s / sg r)
  (foreach sg segs
    (if (and (null r) (<= s (+ (caddr sg) (distance (car sg) (cadr sg)) 1e-9)))
      (setq r (list (polar (car sg) (angle (car sg) (cadr sg)) (- s (caddr sg)))
                    (angle (car sg) (cadr sg))))))
  r)

;; nearest crossing of the ray from p at angle a with a point list
(defun ms-ray-hit (p a pts / far best d i)
  (setq far (polar p a 1e6))
  (while (cdr pts)
    (if (setq i (inters p far (car pts) (cadr pts) T))
      (if (and (> (setq d (distance p i)) 1e-6) (or (null best) (< d (car best))))
        (setq best (list d i))))
    (setq pts (cdr pts)))
  (cadr best))

;; which side of line 1 line 2 is on: 1 left, -1 right
(defun ms-side (pts1 pts2 / sg m a)
  (setq m (nth (/ (length pts2) 2) pts2) sg (car (ms-segs pts1)))
  (setq a (- (angle (car sg) m) (angle (car sg) (cadr sg))))
  (if (> (sin a) 0) 1 -1))

;; The area: line 1, an imaginary line across the far ends, line 2 back, and an
;; imaginary line across the start ends. Edges: ((a b real) ...)
(defun ms-area-edges (pts1 pts2 / out e)
  (foreach e (ms-segs pts1) (setq out (cons (list (car e) (cadr e) T) out)))
  (setq out (cons (list (last pts1) (last pts2) nil) out))
  (foreach e (ms-segs (reverse pts2)) (setq out (cons (list (car e) (cadr e) (if *ms-k2* 'K T)) out)))
  (setq out (cons (list (car pts2) (car pts1) nil) out))
  (vl-remove-if '(lambda (e) (< (distance (car e) (cadr e)) 1e-9)) (reverse out)))

;; pieces of the infinite line through p at angle a that lie inside the area:
;; ((start start-real end end-real) ...)
(defun ms-inside-pieces (p a edges / u far1 far2 hits e i t1 sorted out h1 h2)
  (setq u (list (cos a) (sin a)) far1 (polar p (+ a pi) 1e6) far2 (polar p a 1e6))
  (foreach e edges
    (if (setq i (inters far1 far2 (car e) (cadr e) T))
      (setq hits (cons (list (+ (* (- (car i) (car p)) (car u)) (* (- (cadr i) (cadr p)) (cadr u)))
                             (ms-2d i) (caddr e)) hits))))
  ;; sort by position along the line and drop repeats (a hit on a corner)
  (setq hits (vl-sort hits '(lambda (x y) (< (car x) (car y)))))
  (foreach h hits
    (if (or (null sorted) (> (abs (- (car h) (car (car sorted)))) 1e-6))
      (setq sorted (cons h sorted))))
  (setq sorted (reverse sorted))
  (while (cdr sorted)
    (setq h1 (car sorted) h2 (cadr sorted))
    (setq out (cons (list (cadr h1) (caddr h1) (cadr h2) (caddr h2)) out))
    (setq sorted (cddr sorted)))
  (reverse out))

;; The middle of the area: the points halfway between the two lines, taken at
;; the same fraction of each line's length.
(defun ms-midline (pts1 pts2 / seg1 seg2 l1 l2 fs f s acc out a b)
  (setq seg1 (ms-segs pts1) seg2 (ms-segs pts2) l1 (ms-len pts1) l2 (ms-len pts2))
  (setq f 0)
  (while (<= f 40) (setq fs (cons (/ f 40.0) fs) f (1+ f)))
  (foreach sg seg1 (setq fs (cons (/ (caddr sg) l1) fs)))   ; the corners of both lines
  (foreach sg seg2 (setq fs (cons (/ (caddr sg) l2) fs)))
  (setq fs (vl-sort fs '<))
  (foreach f fs
    (setq a (car (ms-at-station seg1 (min l1 (* f l1))))
          b (car (ms-at-station seg2 (min l2 (* f l2)))))
    (if (and a b)
      (setq s (list (/ (+ (car a) (car b)) 2.0) (/ (+ (cadr a) (cadr b)) 2.0)))
      (setq s nil))
    (if (and s (or (null out) (> (distance s (car out)) 1e-6)))
      (setq out (cons s out))))
  (reverse out))

;; The middle of the area smoothed into one straight line: the best-fit line
;; through the halfway points, pointing from the start ends to the far ends.
;; Returns (centre angle).
(defun ms-straight-mid (pts1 pts2 / mid n mx my sxx syy sxy dx dy a)
  (setq mid (ms-midline pts1 pts2) n (float (length mid)))
  (setq mx (/ (apply '+ (mapcar 'car mid)) n) my (/ (apply '+ (mapcar 'cadr mid)) n)
        sxx 0.0 syy 0.0 sxy 0.0)
  (foreach q mid
    (setq dx (- (car q) mx) dy (- (cadr q) my)
          sxx (+ sxx (* dx dx)) syy (+ syy (* dy dy)) sxy (+ sxy (* dx dy))))
  (setq a (* 0.5 (atan (* 2.0 sxy) (- sxx syy))))
  (if (< (cos (- a (angle (car mid) (last mid)))) 0) (setq a (+ a pi)))
  (list (list mx my) a))

;; Parallel stripes at 45 degrees to the straightened middle line, sp apart
;; measured along it, each cut where it leaves the area. Ends on a real
;; boundary line stop off short of it; ends on an imaginary end line stop on it.
(defun ms-eoff (f off) (cond ((null f) 0.0) ((eq f 'K) *ms-koff*) (T off)))

(defun ms-hatch-area (pts1 pts2 sp off hw minlen / cl c0 a nrm step edges ws wmin wmax k pt p q n pc o1 o2)
  (setq cl (ms-straight-mid pts1 pts2) c0 (car cl)
        a (+ (cadr cl) (if *ms-hturn* *ms-hturn* (/ pi 4.0)))   ; the direction of every stripe
        nrm (+ a (/ pi 2.0))                        ; across the stripes
        step (* sp (sin (/ pi 4.0)))                ; sp along the middle line
        edges (ms-area-edges pts1 pts2) n 0)
  ;; how far the area reaches either side of the middle, across the stripes
  (setq ws (mapcar '(lambda (e) (+ (* (- (car (car e)) (car c0)) (cos nrm))
                                   (* (- (cadr (car e)) (cadr c0)) (sin nrm)))) edges))
  (setq wmin (apply 'min ws) wmax (apply 'max ws))
  (setq k (fix (/ wmin step)))
  (if (> (* k step) wmin) (setq k (1- k)))
  (while (<= (* k step) wmax)
    (setq pt (polar c0 nrm (+ (* k step) (/ step 2.0))))
    (foreach pc (ms-inside-pieces pt a edges)
      (setq p (car pc) q (caddr pc) o1 (ms-eoff (cadr pc) off) o2 (ms-eoff (cadddr pc) off))
      (if (> o1 0) (setq p (ms-between p (caddr pc) o1)))
      (if (> o2 0) (setq q (ms-between q (car pc) o2)))
      (if (and (>= (distance (car pc) (caddr pc)) (+ o1 o2 minlen))
               (>= (distance p q) minlen))
        (progn (ms-hatch-line p q hw) (setq n (1+ n)))))
    (setq k (1+ k)))
  n)

;; ---------------------------------------------------------------------------
;; Hatching up to the edge of the carriageway (Schedule 11 Part 4 items 24-26).
;; Line 1 is the marking's own boundary line, drawn in the direction of travel;
;; line 2 is an existing edge (a kerb, edge line or hard shoulder edge) picked
;; or drawn as a guide that is not kept, and cut to the length of line 1.
;; Stripes at 45 degrees, the end at the edge upstream of the end at the line.
;;   1040.3 lane drop:   solid 200 line, stripes 500 wide 5700 apart, 200 off the edge
;;   1040.4 edge:        broken line as 1040 (4-2 or 6-3, 100), stripes as 1040, 100 off
;;   1040.5 hard shoulder end: 150 taper (only its first leg is drawn; the rest of
;;                       line 1 follows the main carriageway edge line as a guide),
;;                       stripes 500 wide 3700 apart, 300 off the hard shoulder edge
;; ---------------------------------------------------------------------------

;; nearest station along a point list to p
(defun ms-near-station (pts p / best sg a b l t1 q d)
  (foreach sg (ms-segs pts)
    (setq a (car sg) b (cadr sg) l (distance a b))
    (setq t1 (if (< l 1e-9) 0.0
               (max 0.0 (min 1.0 (/ (+ (* (- (car p) (car a)) (- (car b) (car a)))
                                       (* (- (cadr p) (cadr a)) (- (cadr b) (cadr a)))) (* l l))))))
    (setq q (list (+ (car a) (* t1 (- (car b) (car a)))) (+ (cadr a) (* t1 (- (cadr b) (cadr a))))))
    (setq d (distance p q))
    (if (or (null best) (< d (car best))) (setq best (list d (+ (caddr sg) (* t1 l))))))
  (cadr best))

;; the part of a point list between two stations (reversed when s1 > s2)
(defun ms-sub-pts (pts s1 s2 / segs out sg)
  (if (> s1 s2) (reverse (ms-sub-pts pts s2 s1))
    (progn
      (setq segs (ms-segs pts) out (list (car (ms-at-station segs s1))))
      (foreach sg segs
        (if (and (> (caddr sg) s1) (< (caddr sg) s2)) (setq out (cons (car sg) out))))
      (reverse (cons (car (ms-at-station segs s2)) out)))))

;; the edge to hatch up to: picked (and cut to line 1) or drawn as a guide
(defun ms-get-edge (what pts1 / es e pts p)
  (while (and (setq es (entsel (strcat "\nSelect the " what " or <Enter> to draw it: ")))
              (not (member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE"))))
    (princ "\nThat is not a line or polyline."))
  (if es
    (progn (setq pts (ms-pline-pts (car es)))
           (ms-sub-pts pts (ms-near-station pts (car pts1)) (ms-near-station pts (last pts1))))
    (progn
      (if (setq p (getpoint (strcat "\nEnter the start of the " what ", level with the start of the line: ")))
        (setq pts (list (ms-2d p))))
      (while (and p (setq p (getpoint p "\nEnter the next point of the edge <Enter to finish>: ")))
        (setq pts (append pts (list (ms-2d p)))))
      (if (cdr pts) pts))))

(defun c:MSHatchLaneDrop () (ms-hatch-edge "1040.3"))
(defun c:MSHatchEdge () (ms-hatch-edge "1040.4"))
(defun c:MSHatchHardShoulder () (ms-hatch-edge "1040.5"))

(defun ms-hatch-edge (diag / sc lt lw sp hw ob oe msg what r1 e pts1 pts2 n)
  (oldstuff)
  (setq sc (ms-scale))
  (cond ((= diag "1040.3") (setq lt nil lw 0.2 sp 5.7 hw 0.5 ob 0.0 oe 0.2 what "edge of carriageway"
                                 msg "\nEnter the nose of the lane drop line on the edge, then follow the line in the direction of travel: "))
        ((= diag "1040.4") (setq lt (if (= (ms-getd "HatchingLines" "4-2") "6-3") "6-3" "4-2") lw 0.1
                                 sp (/ (ms-num "HatchingSpacing" 3000.0) 1000.0)
                                 hw (/ (ms-num "HatchingWidth" 150.0) 1000.0) ob 0.1 oe 0.1
                                 what "edge of carriageway"
                                 msg "\nEnter the start of the boundary line, in the direction of travel: "))
        (T (setq lt nil lw 0.15 sp 3.7 hw 0.5 ob 0.15 oe 0.3 what "edge of the hard shoulder"
                 msg "\nEnter the nose on the edge of the hard shoulder, then the taper, then follow the main carriageway edge line: ")))
  (if lt (ms-load-ltype lt))
  (setq r1 (ms-draw-lining lt msg nil (* lw sc)))
  (if r1
    (progn
      (setq e (car r1) pts1 (cadr r1))
      (if (and (= diag "1040.5") (cddr pts1))       ; only the taper is a new line
        (progn (command "_.erase" e "")
               (T_Lines)
               (setq e (ms-pline (list (car pts1) (cadr pts1)) (* lw sc) nil))))
      (setq pts2 (ms-get-edge what pts1))))
  (if (and r1 pts2)
    (progn
      (setvar "osmode" 0)
      (T_Lines)
      (setq *ms-k2* T *ms-koff* (* oe sc)
            *ms-hturn* (if (= (ms-side pts1 pts2) 1) (- (/ pi 4.0)) (/ pi 4.0)))
      (setq n (ms-hatch-area pts1 pts2 (* sp sc) (* ob sc) (* hw sc) (* 0.1 sc)))
      (setq *ms-k2* nil *ms-koff* nil *ms-hturn* nil)
      (princ (strcat "\nDiagram " diag ": " (itoa n) " stripes drawn."))))
  (oldback)
  (princ)
)

;; ---------------------------------------------------------------------------
;; Diagram 1041 (Schedule 11 Part 4 item 27): the same area for traffic passing
;; in the same direction on both sides. Chevrons instead of diagonal stripes:
;; each arm at 45 degrees to the straightened middle line (90 degrees between
;; the arms), the point on the middle line facing the start of the lines
;; (towards oncoming traffic). Same boundary lines, widths, spacing and clear
;; distances as 1040; the area is cut off by the same imaginary end lines.
;; ---------------------------------------------------------------------------

;; the part of one chevron arm inside the area: the ray from apex at angle b,
;; as (start start-real end end-real) pieces, starting no nearer than the apex
(defun ms-arm (apex b edges / out pc s1 s2 u)
  (setq u (list (cos b) (sin b)))
  (foreach pc (ms-inside-pieces apex b edges)
    (setq s1 (+ (* (- (car (car pc)) (car apex)) (car u)) (* (- (cadr (car pc)) (cadr apex)) (cadr u)))
          s2 (+ (* (- (car (caddr pc)) (car apex)) (car u)) (* (- (cadr (caddr pc)) (cadr apex)) (cadr u))))
    (cond
      ((<= s2 1e-9))                                      ; behind the apex
      ((< s1 -1e-9) (setq out (cons (list apex nil (caddr pc) (cadddr pc)) out)))  ; apex inside
      (T (setq out (cons pc out)))))
  (reverse out))

(defun ms-trim-piece (pc off minlen / p q)
  (setq p (car pc) q (caddr pc))
  (if (cadr pc) (setq p (ms-between p (caddr pc) off)))
  (if (cadddr pc) (setq q (ms-between q (car pc) off)))
  (if (and (>= (distance (car pc) (caddr pc))
               (+ (if (cadr pc) off 0.0) (if (cadddr pc) off 0.0) minlen))
           (>= (distance p q) minlen))
    (list p q)))

(defun ms-chevron-area (pts1 pts2 sp off hw minlen / cl c0 d edges ts tmin tmax wd t1 apex a1 a2 n l1 l2)
  (setq cl (ms-straight-mid pts1 pts2) c0 (car cl) d (cadr cl)
        edges (ms-area-edges pts1 pts2) n 0)
  ;; how far the area reaches along the middle line, and how wide it is
  (setq ts (mapcar '(lambda (e) (+ (* (- (car (car e)) (car c0)) (cos d))
                                   (* (- (cadr (car e)) (cadr c0)) (sin d)))) edges))
  (setq wd (apply 'max (mapcar '(lambda (e) (abs (+ (* (- (car (car e)) (car c0)) (- (sin d)))
                                                   (* (- (cadr (car e)) (cadr c0)) (cos d))))) edges)))
  (setq tmin (- (apply 'min ts) wd) tmax (apply 'max ts))
  (setq t1 (+ tmin (/ sp 2.0)))
  (while (<= t1 tmax)
    (setq apex (polar c0 d t1))
    (setq l1 (vl-remove 'nil (mapcar '(lambda (pc) (ms-trim-piece pc off minlen))
                                     (ms-arm apex (+ d (/ pi 4.0)) edges)))
          l2 (vl-remove 'nil (mapcar '(lambda (pc) (ms-trim-piece pc off minlen))
                                     (ms-arm apex (- d (/ pi 4.0)) edges))))
    ;; both arms whole from the point: one chevron; otherwise the parts that fit
    (if (and l1 l2 (equal (car (car l1)) apex 1e-6) (equal (car (car l2)) apex 1e-6))
      (progn (ms-hatch-pline (list (cadr (car l1)) apex (cadr (car l2))) hw)
             (setq n (1+ n) l1 (cdr l1) l2 (cdr l2))))
    (foreach pq (append l1 l2) (ms-hatch-line (car pq) (cadr pq) hw) (setq n (1+ n)))
    (setq t1 (+ t1 sp)))
  n)

(defun c:MSHatch () (ms-hatch nil nil))                       ; asks which
(defun c:MSHatchPar () (ms-hatch "Parallel" "1040"))          ; diagram 1040, parallel lines
(defun c:MSHatchTaper () (ms-hatch "Tapered" "1040"))         ; diagram 1040, tapered from a nose
(defun c:MSChevronPar () (ms-hatch "Parallel" "1041"))        ; diagram 1041 chevrons, parallel
(defun c:MSChevronTaper () (ms-hatch "Tapered" "1041"))       ; diagram 1041 chevrons, tapered

(defun ms-hatch (kind style / scale hw sp off lt r1 r2 st n)
  (oldstuff)
  (setq scale (ms-scale))
  (setq hw (* (/ (ms-num "HatchingWidth" 150.0) 1000.0) scale))
  (setq sp (* (/ (ms-num "HatchingSpacing" 3000.0) 1000.0) scale))
  (setq off (* (/ (ms-num "HatchingOffset" 400.0) 1000.0) scale))
  (setq lt (if (= (ms-getd "HatchingLines" "4-2") "6-3") "6-3" "4-2"))
  (if (null style)
    (progn
      (initget "Hatching Chevrons")
      (setq style (if (= (getkword "\nDiagonal hatching (1040) or Chevrons (1041) [Hatching/Chevrons] <Hatching>: ")
                         "Chevrons") "1041" "1040"))))
  (if (null kind)
    (progn
      (initget "Parallel Tapered")
      (setq kind (getkword (strcat "\nDiagram " style " [Parallel/Tapered] <Parallel>: ")))
      (if (null kind) (setq kind "Parallel"))))
  (setq r1 (ms-draw-lining lt (if (= kind "Tapered")
                                  "\nEnter the nose (start) of the first line: "
                                  "\nEnter the start point of the first line: ")
                           nil (* 0.1 scale)))
  (if r1
    (if (= kind "Tapered")
      (setq st (car (cadr r1))
            r2 (ms-draw-lining lt "\nEnter the next point of the second line: " st (* 0.1 scale)))
      (setq r2 (ms-draw-lining lt "\nEnter the start point of the second line: " nil (* 0.1 scale)))))
  (if (and r1 r2)
    (progn
      (setvar "osmode" 0)
      (T_Lines)
      (setq n (if (= style "1041")
                (ms-chevron-area (cadr r1) (cadr r2) sp off hw (* 0.1 scale))
                (ms-hatch-area (cadr r1) (cadr r2) sp off hw (* 0.1 scale))))
      (princ (strcat "\n" (itoa n) " stripes drawn."))))
  (oldback)
  (princ)
)

(defun c:MSHatchP (/ scale hw sp off la r1 r2 rc p1 p2 pc st pt1 pt2 a1 a2 fp i1 i2 acc go)
  (oldstuff)
  (setq scale (ms-scale) la (/ pi 1.3))
  (setq hw (* (/ (ms-num "HatchingWidth" 150.0) 1000.0) scale))
  (setq sp (* (/ (ms-num "HatchingSpacing" 3000.0) 1000.0) scale))
  (setq off (* (/ (ms-num "HatchingOffset" 400.0) 1000.0) scale))
  (setq r1 (ms-draw-lining "4-2" "\nEnter the start point of the first line: " nil (* 0.1 scale)))
  (if r1
    (setq st (car (cadr r1))
          r2 (ms-draw-lining "4-2" "\nEnter the start point of the second line: " st (* 0.1 scale))))
  (if r2 (setq rc (ms-draw-lining nil "\nEnter the start point of the centre line: " st 0.0)))
  (if rc
    (progn
      (setvar "osmode" 0)
      (T_Lines)
      (setq p1 (cadr r1) p2 (cadr r2) pc (cadr rc))
      (setq pt1 (last pc) pt2 (nth 1 pc))
      (setq a1 (+ (angle pt1 pt2) la) a2 (- (angle pt1 pt2) la))
      (setq acc sp go T)
      (while go
        (setq fp (ms-between st pt2 acc))
        (setq i1 (inters fp (polar fp a1 (* 100.0 scale)) st (nth 1 p2) T))
        (setq i2 (inters fp (polar fp a2 (* 100.0 scale)) st (nth 1 p1) T))
        (if (and i1 i2)
          (progn
            (setq i1 (ms-between i1 fp off) i2 (ms-between i2 fp off))
            (ms-hatch-line fp i1 hw)
            (ms-hatch-line fp i2 hw)
            (setq acc (+ acc sp)))
          (setq go nil)))
      (command "_.erase" (car rc) "")
    )
  )
  (oldback)
)

;;; ==========================================================================
;;;  Loops
;;; ==========================================================================

(defun T_Loops ()
  (setq Loops_Layer (ReturnLoopLayer))
  (setq Loops_Colour (ReturnLoopColour))
  (setq Loop_Width (ReturnLoopLineWidth))
  (ms-layer Loops_Layer Loops_Colour)
  (setvar "celtype" "ByLayer")
)

;; common input: returns (spt0 ang len scale) or nil
(defun ms-loop-input (/ spt1 spt2 len ang off scale)
  (setq scale (ReturnScale))
  (setq spt1 (getpoint "\nEnter Nearside at stop line: "))
  (if spt1 (setq spt2 (getpoint spt1 "\nEnter Offside at stop line: ")))
  (if spt2
    (progn
      (setq len (distance spt1 spt2))
      (setq ang (+ (angle spt1 spt2) (degrad 270)))
      (setq off (getdist spt1 "\nEnter distance from stop line: "))
      (if (or (null off) (> off (* scale 300)) (< off 0)) (setq off 0))
      (setvar "osmode" 0)
      (list (polar (ms-2d spt1) ang off) ang len scale)))
)

;; each button draws the outline that Automatic Loops does (ms-al-shape)
(defun ms-loop-draw (kind / in)
  (oldstuff) (T_Loops)
  (if (setq in (ms-loop-input))
    (ms-pline (ms-al-shape kind (car in) (cadr in) (caddr in) (cadddr in)) Loop_Width T))
  (oldback)
)
(defun C:Msll () (ms-loop-draw "Rectangular"))
(defun C:Mchvn () (ms-loop-draw "ChevronN"))
(defun C:Mchvo () (ms-loop-draw "ChevronO"))
(defun C:Mova () (ms-loop-draw "MOVA"))
(defun C:Mbutterfly () (ms-loop-draw "Butterfly"))
(defun C:MbutterflyRev () (ms-loop-draw "ButterflyRev"))

;;; ==========================================================================
;;;  MSAutoLoops: detector loops in every lane at set distances from the stop
;;;  line, measured along the kerb, which can be curved
;;; ==========================================================================
;; The sets of loops: name and the Settings key of its list, "X 39, Y 25, Z 12"
;; (loop name, then metres from the stop line to the loop's near edge).
;; Example distances, to be checked against the scheme's detection design.
;; The SA and SDE defaults are the typical layouts of TAL 2/03: SA adds speed
;; loops at 151 m, double SDE (85th percentile 35-45 mph) at 79 m and triple
;; SDE (over 45 mph) at 91 and 159 m, to System D at 12, 25 and 39 m.
(setq *ms-al-sets* '(("SystemD" "LoopsSystemD" "X 39, Y 25, Z 12")
                     ("SA" "LoopsSA" "SA 151, X 39, Y 25, Z 12")
                     ("SDE2" "LoopsSDE2" "SD 79, X 39, Y 25, Z 12")
                     ("SDE3" "LoopsSDE3" "SD2 159, SD1 91, X 39, Y 25, Z 12")
                     ("MOVA" "LoopsMOVA" "IN 100, X 40")
                     ("Custom" "LoopsCustom" "A 40")))
;; "X 39, Y 25" -> (("X" 39.0) ("Y" 25.0)); a bare number gets no name
(defun ms-al-parse (s / out f sp n d)
  (foreach f (ms-csv-split (vl-string-translate ";" "," s))
    (setq f (vl-string-trim " " f))
    (if (/= f "")
      (progn
        (setq sp (vl-string-search " " f))
        (if sp (setq n (substr f 1 sp) d (atof (substr f (+ sp 2))))
               (setq n "" d (atof f)))
        (if (and sp (= d 0.0) (/= (vl-string-trim " " (substr f (+ sp 2))) "0")) (setq n "" d (atof f)))
        (if (>= d 0.0) (setq out (cons (list n d) out))))))
  (reverse out))
(defun ms-al-list (set / x)
  (setq x (cond ((assoc set *ms-al-sets*)) ((= set "SDE") (assoc "SA" *ms-al-sets*)) (T (car *ms-al-sets*))))
  (ms-getd (cadr x) (caddr x)))
(defun ms-al-loops (set) (ms-al-parse (ms-al-list set)))

;; the kerb's segments, from a polyline (with arcs) or a line
(defun ms-al-segs (e / d c r a1 a2 sw)
  (setq d (entget e))
  (cond
    ((= (cdr (assoc 0 d)) "LINE")
     (list (list (ms-2d (cdr (assoc 10 d))) (ms-2d (cdr (assoc 11 d))) 0.0)))
    ((= (cdr (assoc 0 d)) "ARC")          ; one segment, its bulge from the sweep
     (setq c (ms-2d (cdr (assoc 10 d))) r (cdr (assoc 40 d)) a1 (cdr (assoc 50 d)) a2 (cdr (assoc 51 d))
           sw (- a2 a1))
     (while (<= sw 0.0) (setq sw (+ sw (* 2 pi))))
     (list (list (polar c a1 r) (polar c a2 r) (/ (sin (/ sw 4.0)) (cos (/ sw 4.0))))))
    (T (ms-lt-segs e))))
(defun ms-al-seglen (s / k)
  (if (setq k (ms-lt-arc s)) (* (cadr k) (abs (cadddr k))) (distance (car s) (cadr s))))
;; distance along the kerb at parameter u, and the parameter at distance c
(defun ms-al-chain (segs u / i c)
  (setq i 0 c 0.0)
  (while (< i (min (fix u) (length segs))) (setq c (+ c (ms-al-seglen (nth i segs))) i (1+ i)))
  (if (< i (length segs)) (setq c (+ c (* (- u i) (ms-al-seglen (nth i segs))))))
  c)
(defun ms-al-param (segs c / i l done u)
  (setq i 0)
  (if (< c -1e-9) nil
    (progn
      (while (and (not done) (< i (length segs)))
        (setq l (ms-al-seglen (nth i segs)))
        (if (<= c (+ l 1e-9)) (setq done T u (+ i (if (> l 1e-12) (/ c l) 0.0))) (setq c (- c l) i (1+ i))))
      u)))

;; how far a loop is from the near side and the off side of its lane, on every
;; loop in StandardDetails
(setq *ms-loop-near* 0.3 *ms-loop-off* 0.5)
;; the outline of a loop, sized as the standard details. p0 is the near side of
;; the lane at the loop's distance from the stop line, ang along the lane (away
;; from the stop line), the off side towards ang + 90 degrees, w the lane's
;; width. The distance is to the near edge, or to the centre of a MOVA diamond.
(defun ms-al-shape (kind p0 ang w sc / x a b h p1 p2 p3 p4)
  (setq x (+ ang (/ pi 2)) a (* sc *ms-loop-near*) b (- w (* sc *ms-loop-off*)) h (/ (- b a) (cos (/ pi 4)))
        p1 (polar p0 x a) p2 (polar p0 x b))
  (cond
    ((= kind "MOVA")
     (setq p3 (polar p0 x (/ (+ a b) 2)))
     (list p1 (polar p3 (+ ang pi) (* sc 0.85)) p2 (polar p3 ang (* sc 0.85))))
    ((= kind "ChevronN")
     (setq p2 (polar p1 ang (* sc 1.1)) p3 (polar p2 (+ ang (/ pi 4)) h))
     (list p1 p2 p3 (polar p3 (+ ang pi) (* sc 1.1))))
    ((= kind "ChevronO")
     (setq p1 (polar p2 ang (* sc 1.1)) p3 (polar p1 (- ang (/ pi 4)) h))
     (list p2 p1 p3 (polar p3 (+ ang pi) (* sc 1.1))))
    (T
     (setq h (if (wcmatch kind "Butterfly*") (* sc 2.0) sc)      ; a rectangle is 1.0 m
           p3 (polar p2 ang h) p4 (polar p1 ang h))
     (cond ((= kind "Butterfly") (list p1 p3 p2 p4))
           ((= kind "ButterflyRev") (list p1 p3 p4 p2))
           (T (list p1 p2 p3 p4))))))
;; how far a loop reaches along the lane beyond its distance
(defun ms-al-depth (kind sc)
  (cond ((= kind "MOVA") (* 0.85 sc)) ((= kind "Butterfly") (* 2.0 sc))
        ((member kind '("ChevronN" "ChevronO")) (* 3.0 sc)) (T sc)))

(defun ms-al-opt (key def / v) (if (setq v (cdr (assoc key *ms-al-o*))) v def))

(defun c:MSAutoLoops (/ sc set loops kind lanes w lab pre es kerb segs ps pu u0 c0 s1 dir side n tot
                        miss d c u q tg nv l p0 a k lp txt th pair pd psp i0 i1 v)
  (oldstuff) (ms-kerb-snaps)
  (setq *ms-al-o* *MS-AL-OPTS* *MS-AL-OPTS* nil sc (ms-scale))
  (setq set (ms-al-opt "set" nil))
  (if (null set)
    (progn (initget "SystemD SA SDE2 SDE3 MOVA Custom")
           (setq set (getkword "\nLoops [SystemD/SA/SDE2 (double)/SDE3 (triple)/MOVA/Custom] <SystemD>: "))
           (if (null set) (setq set "SystemD"))))
  (setq loops (ms-al-opt "dist" nil))      ; this group's own distances, from the window
  (if (and (null loops) (null *ms-al-o*))
    (progn (setq v (ms-al-list set)
                 loops (getstring T (strcat "\nName and metres from the stop line for each loop <" v ">: ")))
           (if (= (vl-string-trim " " loops) "") (setq loops v))))
  (setq loops (if loops (ms-al-parse loops) (ms-al-loops set))
        kind (ms-al-opt "shape" (if (= set "MOVA") "MOVA" "Rectangular"))
        lanes (atoi (ms-al-opt "lanes" "0"))
        w (* sc (atof (ms-al-opt "width" (ms-getd "LoopLaneWidth" "3.0"))))
        lab (/= (ms-al-opt "labels" "Yes") "No")
        pre (ms-al-opt "prefix" ""))
  (if (< lanes 1)
    (progn (initget 6) (setq lanes (getint "\nNumber of lanes <1>: ")) (if (null lanes) (setq lanes 1))))
  (cond
    ((null loops) (princ (strcat "\nNo distances were given for the " set " loops.")))
    ((<= w 0) (princ "\nThe lane width must be more than 0."))
    (T
     (while (and (null kerb) (setq es (entsel "\nSelect the kerb line of the approach: ")))
       (if (member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE"))
         (setq kerb (car es))
         (princ "\nThe kerb must be a line or a polyline.")))
     (if kerb (setq segs (ms-al-segs kerb) ps (getpoint "\nPick the stop line at the kerb: ")))
     (if ps (setq pu (getpoint ps "\nPick a point upstream, in the lanes: ")))
     (if pu
       (progn
         (setvar "osmode" 0)
         (T_Loops)
         (setq u0 (car (ms-lt-param segs (ms-2d ps))) c0 (ms-al-chain segs u0)
               tot (ms-al-chain segs (float (length segs)))
               ;; upstream is the way along the kerb towards pu
               tg (ms-lt-dirat segs u0)
               dir (if (> (+ (* (cos tg) (- (car pu) (car ps))) (* (sin tg) (- (cadr pu) (cadr ps)))) 0) 1.0 -1.0)
               ;; and the lanes are on pu's side of the kerb
               q (ms-lt-at segs u0)
               side (if (> (- (* (cos tg) (- (cadr pu) (cadr q))) (* (sin tg) (- (car pu) (car q)))) 0) 1.0 -1.0)
               n 0)
         (foreach l loops
           (setq d (* sc (cadr l)) c (+ c0 (* dir d))
                 pair (wcmatch (strcase (car l)) "SA*,SD*")
                 pd (* sc (ms-num "LoopSpeedDepth" 1.8)) psp (* sc (ms-num "LoopSpeedSpacing" 3.66)))
           (if pair
             (if (or (< (- d pd) 0) (< (+ c0 (* dir (- d pd))) 0) (> (+ c0 (* dir (- d pd))) tot)
                     (< (+ c0 (* dir (+ d psp))) 0) (> (+ c0 (* dir (+ d psp))) tot))
               (setq miss (cons (car l) miss))
               (progn
                 (setq k 0)
                 (while (< k lanes)
                   ;; a speed pair (TAL 2/03, the Speed Discrimination detail): two loops
                   ;; pd deep, upstream edges psp apart, the nearer one's at the distance;
                   ;; one polyline, joined along the kerb side, so it counts as one loop
                   (setq i0 (+ (* k w) (* sc (if (= dir side) *ms-loop-near* *ms-loop-off*)))
                         i1 (- (* (1+ k) w) (* sc (if (= dir side) *ms-loop-off* *ms-loop-near*))))
                   (ms-pline (list (ms-al-pt segs c0 dir side (- d pd) i0) (ms-al-pt segs c0 dir side (- d pd) i1)
                                   (ms-al-pt segs c0 dir side d i1) (ms-al-pt segs c0 dir side d i0)
                                   (ms-al-pt segs c0 dir side (- (+ d psp) pd) i0) (ms-al-pt segs c0 dir side (- (+ d psp) pd) i1)
                                   (ms-al-pt segs c0 dir side (+ d psp) i1) (ms-al-pt segs c0 dir side (+ d psp) i0))
                             Loop_Width T)
                   (setq n (1+ n))
                   (if lab
                     (progn
                       (setq lp (ms-al-pt segs c0 dir side (+ d psp (* 3.0 sc)) (* (+ k 0.5) w))
                             txt (strcat (strcase pre) (car l) (if (> lanes 1) (strcat (if (wcmatch (car l) "*#") "-" "") (itoa (1+ k))) "")))
                       (setq th (ms-label-setup))
                       (command "_.mtext" lp "_H" th "_J" "_MC" "_W" (* 4 th)
                                (strcat txt "\\P{\\H0.6x;@" (ms-al-num (cadr l)) "m}") "")
                       (T_Loops)))
                   (setq k (1+ k)))))
           (if (or (< c 0) (> c tot))
             (setq miss (cons (car l) miss))
             (progn
               (setq u (ms-al-param segs c)
                     q (ms-lt-at segs u)
                     a (+ (ms-lt-dirat segs u) (if (< dir 0) pi 0))      ; along the lane, upstream
                     nv (+ a (* (if (= dir side) 1.0 -1.0) (/ pi 2)))    ; from the kerb into the lanes
                     k 0)
               (while (< k lanes)
                 ;; the shape spans the lane towards a + 90 degrees from its corner
                 (setq p0 (if (equal (ms-al-norm (- nv a)) (/ pi 2) 1e-6)
                            (polar q nv (* k w))
                            (polar q nv (* (1+ k) w))))
                 (ms-pline (ms-al-shape kind p0 a w sc) Loop_Width T)
                 (setq n (1+ n))
                 (if lab
                   (progn
                     (setq lp (polar (polar q nv (* (+ k 0.5) w)) a (+ (ms-al-depth kind sc) (* 1.5 sc)))
                           txt (strcat (strcase pre) (car l) (if (> lanes 1) (strcat (if (wcmatch (car l) "*#") "-" "") (itoa (1+ k))) "")))
                     (setq th (ms-label-setup))
                     (command "_.mtext" lp "_H" th "_J" "_MC" "_W" (* 4 th)
                              (strcat txt "\\P{\\H0.6x;@" (ms-al-num (cadr l)) "m}") "")
                     (T_Loops)))
                 (setq k (1+ k)))))))
         (princ (strcat "\n" (itoa n) " loop(s) placed, " (itoa lanes) (if (= lanes 1) " lane" " lanes") " at "
                        (ms-tab-join (mapcar '(lambda (l) (strcat (if (= (car l) "") "" (strcat (car l) " ")) (ms-al-num (cadr l)) " m")) loops) ", ")
                        " from the stop line."))
         (if miss (princ (strcat "\nThe kerb is too short for: " (ms-tab-join (reverse miss) ", ") ". Draw it further upstream."))))))))
  (oldback))
;; the point cc along the kerb from the stop line (c0) and o out from it into the lanes
(defun ms-al-pt (segs c0 dir side cc o / u q a)
  (setq u (ms-al-param segs (+ c0 (* dir cc))) q (ms-lt-at segs u)
        a (+ (ms-lt-dirat segs u) (if (< dir 0) pi 0)))
  (polar q (+ a (* (if (= dir side) 1.0 -1.0) (/ pi 2))) o))
(defun ms-al-num (x / s)
  (setq s (rtos x 2 2))
  (if (wcmatch s "*`.*") (progn (while (wcmatch s "*0") (setq s (substr s 1 (1- (strlen s))))) (if (wcmatch s "*`.") (setq s (substr s 1 (1- (strlen s)))))))
  s)
(defun ms-al-norm (a)
  (while (< a 0) (setq a (+ a (* 2 pi))))
  (while (>= a (* 2 pi)) (setq a (- a (* 2 pi))))
  a)

;; Loop labels (CreateLoopLBlD / CreateLoopLBlD2 in the DLL)
(defun ms-label-setup (/ sc)
  (ms-layer (ReturnLableLayer) (ReturnLableColour))
  (ms-textstyle)
  (* (ms-scale) (/ (ReturnLableSize) 100.0))
)

(defun c:CreateLoopLBlD (/ sc txt pt)
  (oldstuff) (ms-abs-angles)
  (setq sc (ms-label-setup))
  (while (and (/= "" (setq txt (getstring T "\nEnter Text <Enter to finish>: ")))
              (setq pt (getpoint "\nSelect Position Of Text: ")))
    (command "_.text" pt sc 0 (strcase txt)))
  (oldback)
)

(defun c:CreateLoopLBlD2 (/ sc txt dist pt)
  (oldstuff) (ms-abs-angles)
  (setq sc (ms-label-setup))
  (while (and (/= "" (setq txt (getstring T "\nEnter Text <Enter to finish>: ")))
              (setq dist (getstring "\nEnter Distance: "))
              (setq pt (getpoint "\nSelect Position Of Text: ")))
    (command "_.mtext" pt "_H" sc "_J" "_MC" "_W" (* 3 sc)
             (strcat (strcase txt) "\\P{\\H0.6x;@" dist "m}") ""))
  (oldback)
)

;;; ==========================================================================
;;;  Tactile paving
;;; ==========================================================================

(defun ms-tactile-setup ()
  (ms-layer (ms-getd "TactileLayer" "MS_TactilePaving") (ms-colour "TactileColour" 1))
  (setvar "celtype" "ByLayer")
)

(defun ms-square (p ang size across / p1 p2 p3)
  (setq p1 (polar p ang across) p2 (polar p1 (+ ang (/ pi 2)) size) p3 (polar p2 (+ ang pi) across))
  (ms-pline (list p p1 p2 p3) 0.0 T)
)

;; rows of slabs across the crossing, n rows deep
(defun ms-tactile-rows (start ang width size nrows fillmin / n b a p tw)
  (setq n (fix (+ 0.999999 (/ width size))) b 1)
  (while (<= b nrows)
    (setq p (polar start (+ ang (/ pi 2)) (* size (1- b))) a 1)
    (while (< a n)
      (ms-square p ang size size)
      (setq p (polar p ang size) a (1+ a)))
    (setq tw (- width (* (1- n) size)))
    (if (> tw fillmin) (ms-square p ang size tw))
    (setq b (1+ b)))
)

(defun c:TactilePaving (/ scale size fillmin sp rp ang rear width depth b a p tw td)
  (oldstuff)
  (setq scale (ms-scale))
  (setq size (* (/ (ms-num "TactileSize" 400.0) 1000.0) scale) fillmin (* 0.05 scale))
  (ms-tactile-setup)
  (setq sp (getpoint "\nSelect Right Hand Corner: "))
  (if sp (setq rp (getpoint sp "\nSelect Rear Corner: ")))
  (if rp (setq width (getdist sp "\nSelect Width of Crossing: ")))
  (if width
    (progn
      (setvar "osmode" 0)
      (setq sp (ms-2d sp) rp (ms-2d rp))
      (setq ang (- (angle sp rp) (/ pi 2)) rear (distance sp rp))
      (ms-tactile-rows sp ang width size 2 fillmin)
      (setq tw (- width (* (1- (fix (+ 0.999999 (/ width size)))) size)))
      (setq depth (fix (+ 0.999999 (/ rear size))) b 1)
      (while (<= b (- depth 3))
        (setq p (polar sp (+ ang (/ pi 2)) (* size (+ 1 b))) a 1)
        (repeat 3 (ms-square p ang size size) (setq p (polar p ang size)))
        (setq b (1+ b)))
      (setq td (- rear (* (1- depth) size)))
      (setq p (polar sp (+ ang (/ pi 2)) (* size (max 2 (- depth 1)))))
      (if (> tw fillmin)
        (repeat 3 (ms-square p ang td size) (setq p (polar p ang size))))
    )
  )
  (oldback)
)

(defun ms-tactile-straight (nrows / scale size sp p2)
  (oldstuff)
  (setq scale (ms-scale))
  (setq size (* (/ (ms-num "TactileSize" 400.0) 1000.0) scale))
  (ms-tactile-setup)
  (setq sp (getpoint "\nSelect Right Hand Corner: "))
  (if sp (setq p2 (getpoint sp "\nSelect Width of Crossing: ")))
  (if p2
    (progn
      (setvar "osmode" 0)
      (ms-tactile-rows (ms-2d sp) (angle sp p2) (distance sp p2) size nrows (* 0.05 scale))))
  (oldback)
)
(defun c:TactileStraight2 () (ms-tactile-straight 2))
(defun c:TactileStraight3 () (ms-tactile-straight 3))

;;; ==========================================================================
;;;  Ducting
;;; ==========================================================================

(defun T_Ducting ()
  (setq Ducting_Layer (ReturnDuctLayer))
  (setq Ducting_Colour (ReturnDuctColour))
  (ms-layer Ducting_Layer Ducting_Colour)
)

(defun T_Dline (a) (ms-load-ltype a))

;; Duct lines are one zero-width polyline with a heavy lineweight: CADCraft
;; leaves out the numbers in a linetype on any polyline that has a width.
(setq *ms-duct-lw* "1.00")              ; lineweight in mm for every duct line

(defun Draw_Dct (a lw / prev-ent)
  (setvar "celtype" a)
  (setvar "cecolor" "BYLAYER")
  (setq prev-ent (entlast))
  (vl-cmdf "_.pline")
  (while (not (zerop (getvar "cmdactive")))
    (princ "\nSpecify next point: ")
    (vl-cmdf pause))
  (if (not (eq prev-ent (entlast)))
    (progn
      (ms-plinegen (entlast))
      (command "_.chprop" (entlast) "" "_LW" lw "")
      (if (> L_Scale 0) (command "_.chprop" (entlast) "" "_S" (ms-scale) ""))
      (setvar "lwdisplay" 1)))
)

(defun ms-duct (lt)
  (oldstuff) (T_Ducting) (T_Dline lt)
  (Draw_Dct lt *ms-duct-lw*)
  (oldback)
)
(defun c:MDuct1 () (ms-duct "Duct1"))
(defun c:MDuct2 () (ms-duct "Duct2"))
(defun c:MDuct3 () (ms-duct "Duct3"))
(defun c:MDuct4 () (ms-duct "Duct4"))
(defun c:MDuct5 () (ms-duct "Duct5"))
(defun c:MDuct6 () (ms-duct "Duct6"))
(defun c:MDuct7 () (ms-duct "Duct7"))
(defun c:MDuct8 () (ms-duct "Duct8"))
(defun c:MDuct9 () (ms-duct "Duct9"))
(defun c:MDuctO () (ms-duct "DuctO"))
(defun c:MDuctX () (ms-duct "DuctX"))
(defun c:Mdct1 () (c:MDuct1))
(defun c:Mdct2 () (c:MDuct2))
(defun c:Mdct3 () (c:MDuct3))
(defun c:Mdct4 () (c:MDuct4))
(defun c:Mdct5 () (c:MDuct5))
(defun c:Mdct6 () (c:MDuct6))
(defun c:Mdct7 () (c:MDuct7))
(defun c:Mdct8 () (c:MDuct8))
(defun c:MdctO () (c:MDuctO))
(defun c:MdctX () (c:MDuctX))

(defun c:Mdcol ()
  (oldstuff)
  (T_Ducting)
  (command "-layer" "color" pause Ducting_Layer "")
  (oldback)
)

(defun ms-duct-block (base snap) (oldstuff) (T_Ducting) (ms-insert "T_Ducting" base snap nil) (oldback))
(defun c:Mbox () (ms-duct-block "Mbox" nil))
(defun c:Mlbx () (ms-duct-block "Mlbx" nil))
(defun c:Mpbx () (ms-duct-block "Mpbx" T))
(defun c:MagBox () (ms-duct-block "MagChamber" nil))

;;; ==========================================================================
;;;  Staging
;;; ==========================================================================

(defun T_Staging ()
  (setq Staging_Layer (ReturnStagingLayer))
  (setq Staging_Colour (ReturnStagingColour))
  (ms-layer Staging_Layer Staging_Colour)
)

(defun ms-stage-block (base) (oldstuff) (T_Staging) (ms-insert "T_Staging" base nil nil) (oldback))
(defun c:GA0 () (ms-stage-block "GA0"))
(defun c:GA1 () (ms-stage-block "GA1"))
(defun c:GA2 () (ms-stage-block "GA2"))
(defun c:GA3 () (ms-stage-block "GA3"))
(defun c:GA4 () (ms-stage-block "GA4"))
(defun c:GA5 () (ms-stage-block "GA5"))
(defun c:GA6 () (ms-stage-block "GA6"))
(defun c:STP1 () (ms-stage-block "STP1"))
(defun c:STP2 () (ms-stage-block "STP2"))

;; Arrows to Stop: change green staging arrows into red stop symbols where
;; they stand: GA0 to GA5 become STP2 (traffic), GA6 becomes STP1 (pedestrians).
;; Each keeps its point, rotation, size and layer. Arrows selected before the
;; command are all changed; otherwise pick them one at a time, or W for a box
;; round several. (CADCraft's ssget does not wait for a selection inside a
;; command, so picks and corners are used instead.)
(setq *ms-stage-arrows* "GA0,GA1,GA2,GA3,GA4,GA5,GA6")

(defun ms-stage-stop-one (e / d nm new lay)
  (setq d (entget e) nm (strcase (cdr (assoc 2 d))) lay (cdr (assoc 8 d))
        new (if (= nm "GA6") "STP1" "STP2"))
  (command "-insert" (ms-blockref "T_Staging" new nil) (cdr (assoc 10 d))
           (cdr (assoc 41 d)) (cdr (assoc 42 d)) (ms-deg (cdr (assoc 50 d))))
  (if (/= (entlast) e)
    (progn (entmod (subst (cons 8 lay) (assoc 8 (entget (entlast))) (entget (entlast))))
           (entdel e) 1)
    0))

(defun ms-stage-stop-ss (ss / i n)
  (setq i 0 n 0)
  (while (and ss (< i (sslength ss)))
    (setq n (+ n (ms-stage-stop-one (ssname ss i))) i (1+ i)))
  n)

(defun ms-stage-is-arrow (e)
  (and e (= (cdr (assoc 0 (entget e))) "INSERT")
       (wcmatch (strcase (cdr (assoc 2 (entget e)))) *ms-stage-arrows*)))

(defun c:MSStageStop (/ ss n r p q ab ad done)
  (setq ss (ssget "_I" (list (cons 0 "INSERT") (cons 2 *ms-stage-arrows*))) n 0)
  (oldstuff)
  (setvar "osmode" 0)
  (setvar "attreq" 0)
  (setq ab (getvar "angbase") ad (getvar "angdir"))
  (ms-abs-angles)
  (if ss
    (setq n (ms-stage-stop-ss ss))
    (while (not done)
      (initget "Window")
      (setq r (entsel "\nPick a green arrow to change to a stop symbol, or [Window] round several <done>: "))
      (cond
        ((null r) (setq done T))
        ((= r "Window")
         (if (and (setq p (getpoint "\nFirst corner: ")) (setq q (getcorner p "\nOther corner: ")))
           (progn (setq r (ms-stage-stop-ss (ssget "_C" p q (list (cons 0 "INSERT") (cons 2 *ms-stage-arrows*)))))
                  (if (= r 0) (princ "\nNo green staging arrows in that box."))
                  (setq n (+ n r)))))
        ((ms-stage-is-arrow (car r)) (setq n (+ n (ms-stage-stop-one (car r)))))
        (T (princ "\nThat is not a green staging arrow.")))))
  (setvar "angbase" ab) (setvar "angdir" ad)
  (setvar "attreq" oldattreq)
  (princ (strcat "\n" (itoa n) (if (= n 1) " arrow" " arrows") " changed to stop symbols."))
  (oldback))

;; row of stage boxes (Lisp version)
(defun c:STGBX (/ a b spt sc)
  (oldstuff)
  (T_Staging)
  (ms-textstyle)
  (setq a (getint "\nEnter Number of stage boxes: "))
  (setq spt (getpoint "\nShow insertion point: "))
  (setq sc (ms-scale) b 0)
  (if (and a spt)
    (while (< b a)
      (ms-insert-at "T_Staging" "STGBX" nil (polar spt 0 (* 30 b sc)) sc 0 (list (itoa b)))
      (setq b (1+ b))))
  (oldback)
)

;; stage diagram boxes in rows (StageDiagram in the DLL)
(defun c:StageDiagram (/ ns nr per sc pt x y row a p)
  (oldstuff)
  (T_Staging)
  (ms-textstyle)
  (setq ns (getint "\nEnter number of stage boxes (3): "))
  (setq nr (getint "\nEnter number of rows (1): "))
  (if (or (null ns) (= ns 0)) (setq ns 3))
  (if (or (null nr) (= nr 0)) (setq nr 1))
  (setq per (/ (float ns) nr))
  (setq per (if (< per 1) 1 (fix (+ 0.999999 per))))
  (setq sc (* (ms-scale) (/ (ms-num "StageBoxScale" 100.0) 100.0)))
  (if (setq pt (getpoint "\nSelect Position Of Staging: "))
    (progn
      (ms-refresh-block "Generated" "Stage_Block" nil)
      (setq x (car pt) y (cadr pt) row 1 a 0 p (list x y))
      (while (< a ns)
        (if (= (* per row) a)
          (setq p (list x (- y (* 30 sc row))) row (1+ row)))
        (ms-insert-at "Generated" "Stage_Block" nil p sc 0 (list (itoa a)))
        (setq p (list (+ (car p) (* 30 sc)) (cadr p)) a (1+ a)))))
  (oldback)
)

;; Stage diagram from the Traffic Model. The ribbon works out the stages and sets *MS-STAGES*:
;;   (arrow size, letter height, ((number, column, row, ((block x y degrees) ...), ((letter x y) ...)) ...), junction's name)
;; in metres from the corner of a 30 m box, for boxes at 100%. Drawn with the blocks and letters of this tab.
(defun c:MSStageModel (/ d sc pt f h x y at ts w)
  (setq d *MS-STAGES* *MS-STAGES* nil)
  (if (null d)
    (princ "\nPress Stage Diagram from Model on the ribbon's Staging tab: it reads the stages from the Traffic Model.")
    (progn
      (oldstuff)
      (setq ts (getvar "textsize"))
      (T_Staging)
      (command "_.-LAYER" "_On" Staging_Layer "")
      (ms-textstyle)
      (setq sc (* (ms-scale) (/ (ms-num "StageBoxScale" 100.0) 100.0)) f (* sc (car d)) h (* sc (cadr d)))
      (if (setq pt (getpoint "\nSelect Position Of Staging: "))
        (progn
          (setvar "osmode" 0)
          (ms-refresh-block "Generated" "Stage_Block" nil)
          (foreach b (caddr d)
            (setq x (+ (car pt) (* 30 sc (cadr b))) y (- (cadr pt) (* 30 sc (caddr b))))
            (ms-insert-at "Generated" "Stage_Block" nil (list x y) sc 0 (list (itoa (car b))))
            (foreach a (nth 3 b)
              (ms-insert-at "T_Staging" (car a) nil (list (+ x (* sc (cadr a))) (+ y (* sc (caddr a)))) f (cadddr a) nil))
            (foreach a (nth 4 b)
              (setq at (list (+ x (* sc (cadr a))) (+ y (* sc (caddr a)))))
              (command "_.mtext" at "_H" h "_J" "_MC" "_W" (* 2 h) (car a) "")))
          ;; the junction's name over the middle of the top row, like the letters
          (if (and (nth 3 d) (/= (nth 3 d) ""))
            (progn
              (setq w (* 30 sc (1+ (apply 'max (mapcar '(lambda (b) (if (= (caddr b) 0) (cadr b) 0)) (caddr d))))))
              (command "_.mtext" (list (+ (car pt) (/ w 2.0)) (+ (cadr pt) (* 30 sc) (* 0.6 h))) "_H" h "_J" "_BC" "_W" (max w (* 30 sc)) (nth 3 d) "")))
          (princ (strcat "\n" (itoa (length (caddr d))) " stage(s) drawn from the Traffic Model."))))
      (setvar "textsize" ts)
      (oldback)))
  (princ)
)

;; stage letters (MSStageletter in the DLL)
(defun c:MSStageletter (/ n s pt sc)
  (oldstuff) (ms-abs-angles)
  (setq s (getstring "\nEnter First Phase Letter (A): "))
  (cond ((= s "") (setq n 65))
        ((= (strlen s) 1) (setq n (ascii (strcase s))))
        (T (setq n nil) (alert "Please enter a valid letter")))
  (if n
    (progn
      (T_Staging)
      (ms-textstyle)
      (setq sc (* (ms-scale) (/ (ms-num "StageLetterScale" 100.0) 100.0)))
      (while (and (<= n 98) (setq pt (getpoint "\nSelect Position Of Stage Letter <Enter to finish>: ")))
        (command "_.mtext" pt "_H" (* sc 2) "_J" "_MC" "_W" (* 3 sc) (ms-letter n) "")
        (setq n (1+ n)))))
  (oldback)
)

;;; ==========================================================================
;;;  Furniture
;;; ==========================================================================

(defun T_Furniture ()
  (setq Furniture_Layer (ReturnFurnitureLayer))
  (setq Furniture_Colour (ReturnFurnitureColour))
  (ms-layer Furniture_Layer Furniture_Colour)
)

(defun ms-furn (base snap rot) (oldstuff) (T_Furniture) (ms-insert "T_Furniture" base snap rot) (oldback))
(defun c:MBol () (ms-furn "Bollard" nil nil))
(defun c:BLD () (c:MBol))
(defun c:MRal () (ms-furn "Railing" nil nil))
(defun c:MEsp () (ms-furn "ESP" nil nil))
;; lamp columns: on a layer of their own, and drawn with their arm to the north
(defun c:MLamp () (oldstuff) (ms-layer (ReturnLampLayer) (ms-colour "LampColour" 7)) (ms-insert "T_Furniture" "Lamp Column" nil nil) (oldback))
(defun c:TempBase () (ms-furn "Temporary Base" T nil))

;;; ==========================================================================
;;;  Traffic management
;;; ==========================================================================

(defun T_TM () (ms-layer (ReturnTMLayer) 1))

(defun ms-tm (base) (oldstuff) (T_TM) (ms-insert "T_TM" base nil nil) (oldback))
(defun c:RoadNarrows () (ms-tm "Road Narrows Ahead"))
(defun c:RoadWorks () (ms-tm "Road Works Ahead"))
(defun c:DirectArrow () (ms-tm "Directional Arrow"))
(defun c:TMSymbol () (ms-tm "Sign Symbolic"))
(defun c:TMCone () (ms-tm "Cone"))
(defun c:TMbarrier () (ms-tm "Traffic Barrier"))
(defun c:TMFPCLOSED () (ms-tm "Temporary Footway Closure"))
(defun c:TMSIGSOUT () (ms-tm "Signals Out"))
(defun c:TMPRIORITY () (ms-tm "Priority Over Oncoming Vehicles"))
(defun c:TMPGIVEWAY () (ms-tm "Giveway to oncoming vehicles"))
;; TSRGD Sch 13 Pt 6 (Additional Temporary Signs)
(defun c:TMMobileLanes () (ms-tm "Mobile Works Lanes Closed"))      ; item 9, diagram 7402
(defun c:TMMobileKeep () (ms-tm "Mobile Works Keep Right"))         ; item 10, diagram 7403
(defun c:TMMaintPlate () (ms-tm "Maintenance Vehicle Plate"))       ; item 12, diagram 7404
(defun c:TMLaneAvail () (ms-tm "Temporary Lane Availability"))      ; item 13, diagram 7202.1
(defun c:TMLayoutLanes () (ms-tm "Temporary Layout Lane Restrictions")) ; item 14, diagram 7243
(defun c:TMLayoutDest () (ms-tm "Temporary Layout Destinations"))   ; item 15, diagram 7244
(defun c:TMLayoutRejoin () (ms-tm "Temporary Layout Rejoin"))       ; item 16, diagram 7245
(defun c:TMStopPolice () (ms-tm "Stop Police"))                     ; item 17, diagram 633
(defun c:TMStopCycle () (ms-tm "Stop Cycle Event"))                 ; item 18, diagram 633.1
(defun c:TMNoStopping () (ms-tm "Temporary No Stopping"))           ; item 21, diagram 636.2
(defun c:TMPoliceSlow () (ms-tm "Police Slow"))                     ; item 23, diagram 829.1
(defun c:TMPoliceAccident () (ms-tm "Police Accident"))             ; item 24, diagram 829.2
(defun c:TMPoliceHardShoulder () (ms-tm "Police Use Hard Shoulder")) ; item 25, diagram 829.3
(defun c:TMPoliceRejoin () (ms-tm "Police Rejoin Main Carriageway")) ; item 26, diagram 829.4
(defun c:TMCheckLane () (ms-tm "Check Point Lanes"))                ; item 27, diagram 832.7
;; item 37, diagram 7014: one of its wordings, then AHEAD or a distance in yards
;; (to the nearest 10, as the regulations ask) in place of it
(defun c:TMChangesAhead (/ st v f)
  (oldstuff)
  (T_TM)
  (setq st (ms-state "Changes Ahead") f (* (ms-scale) (ms-size-setting "T_TM" "Changes Ahead")))
  (initget 6)
  (setq v (getint "\nDistance in yards, or Enter for AHEAD: "))
  (setq v (if v (strcat (itoa (* 10 (max 1 (fix (/ (+ v 5) 10.0))))) " yds") "AHEAD"))
  (setvar "attreq" 1)
  (ms-abs-angles)
  (prompt (strcat "\nInsert " st ": "))
  (command "-insert" (ms-blockref "T_TM" "Changes Ahead" st) pause f f 0 v)
  (ms-rotate-north (entlast))
  (setvar "attreq" oldattreq)
  (oldback)
)

;;; ==========================================================================
;;;  Signs General: TSRGD 2016 Schedule 12 Part 20 warning and regulatory
;;;  symbols (blocks in CADCraft/Blocks/T_Signs, made by Tools/make_signs.py)
;;; ==========================================================================

(defun T_Signs () (ms-layer (ReturnSignsLayer) 1))
(defun ms-sign (base) (oldstuff) (T_Signs) (ms-insert "T_Signs" base nil nil) (oldback))

;; A sign made with the Sign Builder on the ribbon: the ribbon saves it as a
;; drawing, drawn at full size in metres with its base point at the bottom
;; middle, and sets *MS-SIGN-FILE* and *MS-SIGN-NAME* (the block name) before
;; running this. Inserted on the
;; signs layer, scaled to the drawing units, turned from north like the
;; other signs.
(defun c:MSSignInsert ()
  (if (and *MS-SIGN-FILE* (findfile *MS-SIGN-FILE*))
    (progn
      (oldstuff) (T_Signs)
      (setvar "attreq" 0)
      (ms-abs-angles)
      (prompt "\nInsert the sign: ")
      ;; the name comes from what is on the sign, so a block of that name
      ;; already in the drawing is the same sign: insert it by name
      (command "-insert" (if (and *MS-SIGN-NAME* (tblsearch "BLOCK" *MS-SIGN-NAME*)) *MS-SIGN-NAME* *MS-SIGN-FILE*)
               pause (ms-scale) (ms-scale) 0)
      (ms-rotate-north (entlast))
      (setvar "attreq" oldattreq)
      (oldback))
    (princ "\nMake a sign with the Sign Builder on the Signs General tab first."))
  (princ)
)
;; Put the Sign Builder's sign in place of one on the drawing, at its point, angle and scale and on its layer: the one
;; whose handle the ribbon has put in *MS-SIGN-OLD*, or else one that is clicked. *MS-SIGN-NEW* is the new one's handle.
(defun ms-sign-is-built (e / n)
  (and e (= (cdr (assoc 0 (entget e))) "INSERT")
       (setq n (strcase (cdr (assoc 2 (entget e)))))
       (wcmatch n "MS-FLAG-????????,MS-STACK-????????,MS-ROUTE-????????,MS-LANE-????????,MS-MAP-????????,MS-GANTRY-????????,MS-DIVERSION-????????,MS-SIGN-????????")))
(defun ms-sign-swap (e / d)
  (setq d (entget e))
  (if (= 4 (logand 4 (cdr (assoc 70 (tblsearch "LAYER" (cdr (assoc 8 d)))))))       ; locked: leave it as it is
    nil
    (ms-sign-swap-do e d)))
(defun ms-sign-swap-do (e d / new)
  (command "-insert" (if (and *MS-SIGN-NAME* (tblsearch "BLOCK" *MS-SIGN-NAME*)) *MS-SIGN-NAME* *MS-SIGN-FILE*)
           (cdr (assoc 10 d)) (cdr (assoc 41 d)) (cdr (assoc 42 d)) (ms-deg (cdr (assoc 50 d))))
  (setq new (entlast))
  (if (/= new e)
    (progn
      (entmod (subst (assoc 8 d) (assoc 8 (entget new)) (entget new)))
      (entdel e)
      (setq *MS-SIGN-NEW* (cdr (assoc 5 (entget new)))))))
(defun c:MSSignReplace (/ e r done)
  (if (and *MS-SIGN-FILE* (findfile *MS-SIGN-FILE*))
    (progn
      (oldstuff) (T_Signs)
      (setvar "attreq" 0) (setvar "osmode" 0)
      (ms-abs-angles)
      (if *MS-SIGN-OLD*
        (setq e (handent *MS-SIGN-OLD*))
        (while (not done)
          (setq r (entsel "\nClick the sign to replace <Enter to stop>: "))
          (cond ((null r) (setq done T))
                ((ms-sign-is-built (car r)) (setq e (car r) done T))
                (T (princ "\nThat was not made with the Sign Builder.")))))
      (setq *MS-SIGN-OLD* nil)
      (if (ms-sign-is-built e)
        (princ (if (ms-sign-swap e) "\nSign replaced." "\nThe sign could not be replaced. Is its layer locked?")))
      (oldback))
    (princ "\nMake a sign with the Sign Builder on the ribbon first."))
  (princ)
)
;; For Saved Signs on the ribbon: a sign as "handle|block|x|y|scale|turn;", and all those on the drawing.
;; The ribbon leaves out the other blocks with names like these.
(defun ms-built-sign (e / d)
  (if (and e (setq d (entget e)) (= (cdr (assoc 0 d)) "INSERT"))
    (strcat (cdr (assoc 5 d)) "|" (cdr (assoc 2 d)) "|" (rtos (cadr (assoc 10 d)) 2 6) "|" (rtos (caddr (assoc 10 d)) 2 6)
            "|" (rtos (cond ((cdr (assoc 41 d))) (1.0)) 2 6) "|" (rtos (cond ((cdr (assoc 50 d))) (0.0)) 2 6) ";")
    ""))
(defun ms-built-signs (/ ss i out)
  (setq ss (ms-ss-model (ssget "_X" '((0 . "INSERT") (2 . "MS-*-????????")))) i 0 out nil)
  (if ss (repeat (sslength ss) (setq out (cons (ms-built-sign (ssname ss i)) out) i (1+ i))))
  (if out (apply 'strcat out) ""))
;; on the Signs General tab and layer; the blocks are kept with the furniture
(defun c:WarningLab () (oldstuff) (T_Signs) (ms-insert "T_Furniture" "Warning Sign" nil nil) (oldback))
(defun c:SigsAhead () (oldstuff) (T_Signs) (ms-insert "T_Furniture" "Signals Ahead" nil nil) (oldback))
(defun c:SGSteepDown () (ms-sign "Steep Hill Downwards"))                 ; item 1
(defun c:SGSteepUp () (ms-sign "Steep Hill Upwards"))                     ; item 2
(defun c:SGHumpBridge () (ms-sign "Hump Bridge"))                         ; item 3
(defun c:SGSwingBridge () (ms-sign "Opening or Swing Bridge"))            ; item 4
(defun c:SGTunnel () (ms-sign "Tunnel"))                                  ; item 5
(defun c:SGHeadroom () (ms-sign "Maximum Headroom"))                      ; item 6
(defun c:SGZebra () (ms-sign "Zebra Crossing"))                           ; item 7
(defun c:SGCattleGrid () (ms-sign "Cattle Grid"))                         ; item 8
(defun c:SGGate () (ms-sign "Gate"))                                      ; item 9
(defun c:SGGates () (ms-sign "Gates"))                                    ; item 10
(defun c:SGFord () (ms-sign "Ford"))                                      ; item 11
(defun c:SGWaterCourse () (ms-sign "Water Course Alongside Road"))        ; item 12
(defun c:SGRoadHump () (ms-sign "Road Hump"))                             ; item 13
(defun c:SGLevelGate () (ms-sign "Level Crossing with Gate or Barrier"))  ; item 14
(defun c:SGLevelNoGate () (ms-sign "Level Crossing without Gate or Barrier")) ; item 15
(defun c:SGTram () (ms-sign "Tramcars Crossing"))                         ; item 16
(defun c:SGCable () (ms-sign "Overhead Electric Cable"))                  ; item 17
(defun c:SGCycle () (ms-sign "Cycle Crossing"))                           ; item 18
(defun c:SGNoTurn () (ms-sign "No Right Turn"))                           ; item 19
(defun c:SGNoUTurn () (ms-sign "No U-Turn"))                              ; item 20
(defun c:SGNoEntry () (ms-sign "No Entry"))                               ; item 21
(defun c:SGNoVehicles () (ms-sign "No Vehicles"))                         ; item 22
(defun c:SGNoMotorVehicles () (ms-sign "Motor Vehicles Prohibited"))      ; item 23
(defun c:SGGoodsWeight () (ms-sign "Goods Vehicle Weight Limit"))         ; item 24
(defun c:SGStructuralWeight () (ms-sign "Structural Weight Limit"))       ; item 25
(defun c:SGNoExplosives () (ms-sign "No Explosives"))                     ; item 26
(defun c:SGTunnelGoods () (ms-sign "Tunnel Dangerous Goods"))             ; item 27
(defun c:SGNoBuses () (ms-sign "Buses Prohibited"))                       ; item 28
(defun c:SGNoCars () (ms-sign "Motor Vehicles Except Solo Motorcycles"))  ; item 29
(defun c:SGNoCaravans () (ms-sign "Towed Caravans Prohibited"))           ; item 30
(defun c:SGNoMotorcycles () (ms-sign "Solo Motorcycles Prohibited"))      ; item 31
(defun c:SGNoHorseDrawn () (ms-sign "Horse Drawn Vehicles Prohibited"))   ; item 32
(defun c:SGLengthLimit () (ms-sign "Length Limit"))                       ; item 33
(defun c:SGWidthLimit () (ms-sign "Width Limit"))                         ; item 34
(defun c:SGHeightLimit () (ms-sign "Height Limit"))                       ; item 35
(defun c:SGBusCycleTaxi () (ms-sign "Buses Cycles and Taxis Only"))       ; item 36
(defun c:SGBusCycleMoto () (ms-sign "Buses Cycles and Motorcycles Only")) ; item 37
(defun c:SGBusCycleMotoTaxi () (ms-sign "Buses Cycles Motorcycles and Taxis Only")) ; item 38
(defun c:SGTramOnly () (ms-sign "Trams Only"))                            ; item 39
(defun c:SGTramBus () (ms-sign "Trams and Buses Only"))                   ; item 40
(defun c:SGTramBusCycle () (ms-sign "Trams Buses and Cycles Only"))       ; item 41
(defun c:SGTramBusCycleTaxi () (ms-sign "Trams Buses Cycles and Taxis Only")) ; item 42
(defun c:SGTramBusCycleMotoTaxi () (ms-sign "Trams Buses Cycles Motorcycles and Taxis Only")) ; item 43
(defun c:SGDistancePlate () (ms-sign "Distance Plate"))                   ; item 44
(defun c:SGExceptPlate () (ms-sign "Exception Plate"))                    ; item 45
;; speed limits: Sch 10 Pt 2 items 1 to 8
(defun c:SGSpeedLimit () (ms-sign "Speed Limit"))
(defun c:SGNational () (ms-sign "National Speed Limit"))
(defun c:SGMinimum () (ms-sign "Minimum Speed Limit"))
(defun c:SGMinimumEnd () (ms-sign "End of Minimum Speed Limit"))
(defun c:SGZone20 () (ms-sign "20 mph Zone"))
(defun c:SGZone20End () (ms-sign "20 mph Zone Ends"))
(defun c:SGZone40 () (ms-sign "40 mph Zone"))
;; Sch 14 Pt 2 item 29, diagram 543.1: the plate for Signals Ahead. It hangs from its
;; insertion point, so it goes in at the sign's (the insertion snap is on for the pick).
(defun c:SGPartTime (/ st v f)
  (oldstuff)
  (T_Signs)
  (setq st (ms-state "Part Time Signals Plate") f (* (ms-scale) (ms-size-setting "T_Signs" "Part Time Signals Plate")))
  (initget 6)
  (setq v (getint "\nDistance in yards, or Enter for none: "))
  (setvar "attreq" 1)
  (ms-abs-angles)
  (setvar "osmode" (if (< oldsnap 16384) (logior oldsnap 64) 64))
  (prompt "\nPick the bottom centre of the sign it goes under: ")
  (command "-insert" (ms-blockref "T_Signs" "Part Time Signals Plate" (if v (strcat st " with distance") st)) pause)
  (setvar "osmode" oldsnap)
  (if v (command f f 0 (strcat (itoa v) " yds")) (command f f 0))
  (ms-rotate-north (entlast))
  (setvar "attreq" oldattreq)
  (oldback)
)

;;; ==========================================================================
;;;  Temporary Signs (TSRGD 2016 Schedule 13 Part 2: signs for use in
;;;  temporary situations, and Schedule 14 Part 2 items 58 to 67). Inserted at the bottom of the plate (or of the
;;;  triangle when there is no plate); the plate is picked as the type.
;;; ==========================================================================
;;; ==========================================================================
;;;  Safety at Street Works: the layouts of "Safety at Street Works and Road
;;;  Works, A Code of Practice" (2013), drawn along a kerb from the existing
;;;  Traffic Management, Temporary Signs and Signals blocks:
;;;    Basic   basic layout with a works vehicle (page 21)
;;;    GiveTake traffic control by give and take, 30 mph or less (page 57)
;;;    Priority traffic control by priority signs (page 59)
;;;    Signals  traffic control by portable traffic signals (page 65)
;;;  Sizes from "Setting out site", the table inside the back cover. The
;;;  ribbon's picker passes its choices in *MS-SW-OPTS*.
;;; ==========================================================================
;; road: key, name, visibility (m), D from and to, taper length T for works
;; 1 to 7 m wide, cones in it, lights in it, S, E from and to, signs (mm), speeds
(setq *ms-sw-roads*
  '(("S30" "Single carriageway, 30 mph or less" 60 20 45 (13 26 39 52 65 78 91) (4 4 6 7 9 10 12)
     (0 0 0 0 0 0 0) 0.5 10 30 600 (30 20))
    ("S40" "Single carriageway, 40 mph" 60 45 110 (20 40 60 80 100 120 140) (4 6 8 10 13 15 17)
     (3 5 7 9 12 14 16) 0.5 30 45 750 (40))
    ("S50" "Single carriageway, 50 mph or more" 75 275 450 (25 50 75 100 125 150 175) (4 7 10 13 15 18 21)
     (3 6 9 12 14 17 20) 1.2 30 45 750 (50 60))
    ("D40" "All-purpose dual carriageway, 40 mph or less" 60 110 275 (25 50 75 100 125 150 175)
     (4 7 10 13 15 18 21) (3 6 9 12 14 17 20) 0.5 30 45 750 (40 30 20))))
(setq *ms-sw-layouts*
  '(("Basic" "Basic layout with a works vehicle")
    ("GiveTake" "Traffic control by give and take")
    ("Priority" "Traffic control by priority signs")
    ("Signals" "Traffic control by portable traffic signals")
    ("StopGo" "Traffic control by Stop/Go boards")))
;; longways clearance L and clearance to the works vehicle C, by speed limit
(defun ms-sw-lclear (v) (cond ((<= v 30) 0.5) ((<= v 40) 15.0) ((<= v 50) 30.0) (T 60.0)))
(defun ms-sw-cclear (v) (if (<= v 30) 2.0 5.0))

(defun ms-sw-o (k d / v) (if (setq v (cdr (assoc k *ms-sw-o*))) v d))
(defun ms-sw-n (k d / v)
  (if (setq v (cdr (assoc k *ms-sw-o*))) (if (numberp v) (float v) (atof v)) d))

;; the kerb point cc metres along the works direction from the start of the
;; works (beyond the ends of the kerb, along its end directions), with the
;; direction of travel of the traffic beside the works there
(defun ms-sw-base (cc / c u q a n)
  (setq c (+ *sw-c0* (* *sw-dir* cc *sw-sc*)) n (float (length *sw-segs*)))
  (cond ((< c 0.0) (setq a (ms-lt-dirat *sw-segs* 0.0) q (polar (ms-lt-at *sw-segs* 0.0) a c)))
        ((> c *sw-tot*) (setq a (ms-lt-dirat *sw-segs* n) q (polar (ms-lt-at *sw-segs* n) a (- c *sw-tot*))))
        (T (setq u (ms-al-param *sw-segs* c))
           (if (null u) (setq u n))
           (setq q (ms-lt-at *sw-segs* u) a (ms-lt-dirat *sw-segs* u))))
  (list q (+ a (if (< *sw-dir* 0) pi 0.0))))
;; from the kerb into the carriageway, for travel direction a
(defun ms-sw-nv (a) (+ a (if (= *sw-dir* *sw-side*) (/ pi 2) (/ pi -2))))
;; the point cc along and o metres out from the kerb into the road
(defun ms-sw-p (cc o / b) (setq b (ms-sw-base cc)) (polar (car b) (ms-sw-nv (cadr b)) (* o *sw-sc*)))
(defun ms-sw-in (cc) (ms-sw-nv (cadr (ms-sw-base cc))))
(defun ms-sw-f (cat base) (* (ms-block-factor base) (ms-size-setting cat base)))
;; signs, posts and arrows: the size chosen in the window, else the Settings size
(defun ms-sw-sf (cat base)
  (if (> *sw-pct* 0) (* (ms-block-factor base) (/ *sw-pct* 100.0)) (ms-sw-f cat base)))
(defun ms-sw-ins (cat base st pt f rot)
  (setq *sw-count* (1+ *sw-count*))
  (ms-insert-at cat base st pt f (ms-deg rot) nil))

;; n points from (c1 o1) to (c2 o2), both ends included
(defun ms-sw-line (c1 o1 c2 o2 n / i f out)
  (setq i 0 n (max n 2))
  (while (< i n)
    (setq f (/ i (float (1- n))) out (cons (list (+ c1 (* f (- c2 c1))) (+ o1 (* f (- o2 o1)))) out) i (1+ i)))
  (reverse out))
;; how many points so that they are no more than sp metres apart
(defun ms-sw-nsp (c1 o1 c2 o2 sp)
  (1+ (max 1 (fix (+ (/ (distance (list c1 o1) (list c2 o2)) sp) 0.999)))))

;; a sign: its post (Sign Symbolic) just behind the kerb, or behind the far
;; kerb for the opposing traffic, and the sign itself beside it, turned to face
;; the traffic it is for: its top points the way that traffic goes
(defun ms-sw-sign (cat base st cc far)
  (if far (ms-sw-sign-at cat base st cc (+ *sw-rw* 0.5) T T nil)
          (ms-sw-sign-at cat base st cc -0.5 nil nil nil)))
;; the same with the post o metres out from the kerb, the sign beyond it
;; (into: further from the kerb) or before it; rev: for the opposing traffic.
;; yds: a distance plate under the sign. Returns where the sign went.
(defun ms-sw-sign-at (cat base st cc o into rev yds / a nv post away up fp f gap sp)
  (setq a (cadr (ms-sw-base cc)) nv (ms-sw-nv a)
        post (ms-sw-p cc o)
        away (if into nv (+ nv pi))
        up (if rev (+ a pi) a)
        fp (ms-sw-sf "T_TM" "Sign Symbolic") f (ms-sw-sf cat base)
        gap (+ (* 0.78 fp) (* 0.3 *sw-sc*))
        sp (polar (polar post away (+ gap (* 1.2 f))) up (- f)))
  (ms-sw-ins "T_TM" "Sign Symbolic" nil post fp (if into nv (+ nv pi)))
  (ms-sw-ins cat base st sp f (- up (/ pi 2)))
  (if yds (ms-sw-plate sp up yds))
  (setq *sw-signs* (1+ *sw-signs*))
  sp)
;; a distance plate under a sign at sp whose top points up: the Distance Plate
;; block for 100, 200 or 500 yds, else one drawn with its distance
(defun ms-sw-plate (sp up yds / f pp q k h)
  (setq f (ms-sw-sf "T_Signs" "Distance Plate") pp (polar sp up (* -0.7 f)))
  (if (member yds '(100 200 500))
    (ms-sw-ins "T_Signs" "Distance Plate" (strcat (itoa yds) " yds") pp f (- up (/ pi 2)))
    (progn
      (defun q (x y) (polar (polar pp up (* y f)) (- up (/ pi 2)) (* x f)))
      (setq h (* 0.3 f))
      (ms-sw-fillpts (list (q -0.92 0.0) (q 0.92 0.0) (q 0.92 0.5) (q -0.92 0.5)) "RGB:255,255,255" "250" f)
      (setvar "cecolor" "250")
      (command "_.text" "_J" "_MC" (q 0.0 0.25) h (ms-deg (- up (/ pi 2))) (strcat (itoa yds) " yds"))
      (setvar "cecolor" "BYLAYER"))))
;; a closed outline round four points, filled with col: a band across them
(defun ms-sw-fillpts (pts col edge f / m1 m2)
  (setq m1 (mapcar '(lambda (a b) (/ (+ a b) 2.0)) (nth 0 pts) (nth 3 pts))
        m2 (mapcar '(lambda (a b) (/ (+ a b) 2.0)) (nth 1 pts) (nth 2 pts)))
  (setvar "cecolor" col)
  (ms-pline (list m1 m2) (distance (nth 0 pts) (nth 3 pts)) nil)
  (setvar "cecolor" edge)
  (ms-pline pts (* 0.02 f) T)
  (setvar "cecolor" "BYLAYER"))
;; yards, rounded to 10, for metres m
(defun ms-sw-yds (m) (* 10 (fix (+ (/ m 9.144) 0.5))))

;; portable signals and Stop/Go boards: how far before the cones the signs after Road
;; Works Ahead (at d) go, for n warning signs with it, and last of all WAIT HERE: 15 m
;; before the cones, or nearer when d is too short for the signs to be 10 m apart. The
;; warning signs divide d equally if that leaves 10 m to WAIT HERE, else spread evenly.
(defun ms-sw-advance (d n / w g k out)
  (setq w (min 15.0 (max (/ d (+ n 1.0)) (- d (* 10.0 n)))) out (list w) k 1
        g (if (>= (- (/ d (float n)) w) 10.0) nil (/ (- d w) n)))
  (while (< k n)
    (setq out (cons (if g (+ w (* k g)) (/ (* d k) (float n))) out) k (1+ k)))
  out)
;; a portable signal: pole and primary head facing the traffic it stops
(defun ms-sw-signal (cc o far / nv p)
  (setq nv (ms-sw-in cc) p (ms-sw-p cc o))
  (ms-sw-ins "T_Signals" "Mpole" "Standard Pole" p (ms-sw-f "T_Signals" "Mpole") 0.0)
  (ms-sw-ins "T_Signals" "Mpri" "P- F Green" p (ms-sw-f "T_Signals" "Mpri") (if far nv (+ nv pi))))

;; traffic barriers across the lane at cc, from o1 to o2 out from the kerb
(defun ms-sw-barrier (cc o1 o2 / p1 p2 l k i f a)
  (setq p1 (ms-sw-p cc o1) p2 (ms-sw-p cc o2) l (distance p1 p2) a (angle p1 p2)
        f (ms-sw-f "T_TM" "Traffic Barrier") k (max 1 (fix (+ (/ l (* 2.52 f)) 0.999))) i 0)
  (while (< i k)
    (ms-sw-ins "T_TM" "Traffic Barrier" nil (polar p1 a (* (+ i 0.5) (/ l k))) f a)
    (setq i (1+ i))))

;; a band from cc1 to cc2 along the kerb, o1 to o2 out from it, filled in colour
(defun ms-sw-fill (cc1 cc2 o1 o2 col / n i pts)
  (setq n (max 1 (fix (+ (/ (abs (- cc2 cc1)) 2.0) 0.999))) i 0)
  (while (<= i n) (setq pts (cons (ms-sw-p (+ cc1 (* (- cc2 cc1) (/ i (float n)))) (/ (+ o1 o2) 2.0)) pts) i (1+ i)))
  (setvar "cecolor" col)
  (ms-pline (reverse pts) (* (abs (- o2 o1)) *sw-sc*) nil)
  (setvar "cecolor" "BYLAYER"))
;; the works vehicle as the book draws it: a van seen from above, 5.3 m by 1.95 m,
;; its front at u0 along the kerb facing the oncoming traffic, its near side o1 out
(defun ms-sw-van (u0 o1 / pp band)
  (defun pp (u v) (ms-sw-p (+ u0 u) (+ o1 v)))
  (defun band (u1 u2 v1 v2 col) (ms-sw-fill (+ u0 u1) (+ u0 u2) (+ o1 v1) (+ o1 v2) col))
  (band 0.35 5.15 0.08 1.87 "RGB:255,236,0")                 ; the body, yellow
  (band 0.1 0.4 0.4 1.55 "RGB:255,236,0")                    ; the bonnet
  (band 0.78 1.28 0.32 1.63 "RGB:196,206,212")               ; windscreen
  (band 1.6 3.0 0.1 0.22 "RGB:196,206,212")                  ; side windows
  (band 3.1 4.8 0.1 0.22 "RGB:196,206,212")
  (band 1.6 3.0 1.73 1.85 "RGB:196,206,212")
  (band 3.1 4.8 1.73 1.85 "RGB:196,206,212")
  (band 5.0 5.17 0.4 1.55 "RGB:196,206,212")                 ; rear window
  (band 3.85 4.05 0.42 1.53 "RGB:245,150,40")                ; the amber beacon bar
  (setvar "cecolor" "250")
  (ms-pline (list (pp 0.15 0.35) (pp 0.05 0.7) (pp 0.05 1.25) (pp 0.15 1.6) (pp 0.45 1.88) (pp 5.0 1.9)
                  (pp 5.22 1.75) (pp 5.3 0.97) (pp 5.22 0.2) (pp 5.0 0.05) (pp 0.45 0.07))
            (* 0.03 *sw-sc*) T)
  (ms-pline (list (pp 0.72 0.3) (pp 0.66 0.97) (pp 0.72 1.65) (pp 1.3 1.55) (pp 1.3 0.4)) (* 0.02 *sw-sc*) T)
  (ms-pline (list (pp 1.45 0.32) (pp 4.95 0.32)) (* 0.015 *sw-sc*) nil)      ; the roof's edges
  (ms-pline (list (pp 1.45 1.63) (pp 4.95 1.63)) (* 0.015 *sw-sc*) nil)
  (ms-pline (list (pp 0.95 0.06) (pp 0.88 -0.14)) (* 0.07 *sw-sc*) nil)      ; mirrors
  (ms-pline (list (pp 0.95 1.89) (pp 0.88 2.09)) (* 0.07 *sw-sc*) nil)
  (setvar "cecolor" "1")
  (ms-pline (list (pp 3.85 0.42) (pp 4.05 0.42) (pp 4.05 1.53) (pp 3.85 1.53)) (* 0.015 *sw-sc*) T)
  (setvar "cecolor" "BYLAYER"))
;; a closed outline from cc1 to cc2 along the kerb, o1 to o2 out from it
(defun ms-sw-area (cc1 cc2 o1 o2 w / n i pts)
  (setq n (max 1 (fix (+ (/ (abs (- cc2 cc1)) 2.0) 0.999))) i 0)
  (while (<= i n) (setq pts (cons (ms-sw-p (+ cc1 (* (- cc2 cc1) (/ i (float n)))) o1) pts) i (1+ i)))
  (setq pts (reverse pts) i n)
  (while (>= i 0) (setq pts (append pts (list (ms-sw-p (+ cc1 (* (- cc2 cc1) (/ i (float n)))) o2))) i (1- i)))
  (ms-pline pts (* w *sw-sc*) T))

(defun ms-sw-num (x) (ms-al-num x))

(defun c:MSStreetWorks (/ inner vr le lay road row speed ww s w col tl ncones nlights d e lc cc veh lamps note es kerb z drawn
                          p1 p2 pf u1 u2 c1 c2 pr q tg lw two a te ts xe taper rest pts i k lit sz far lname
                          warn th np txt fl o1 f pt wh)
  (oldstuff) (ms-kerb-snaps)
  (setq *ms-sw-o* *MS-SW-OPTS* *MS-SW-OPTS* nil *sw-sc* (ms-scale) *sw-count* 0 *sw-signs* 0
        *sw-pct* (ms-sw-n "signpct" 0.0))
  (setq lay (ms-sw-o "layout" nil))
  (if (null lay)
    (progn (initget "Basic GiveTake Priority Signals StopGo")
           (setq lay (getkword "\nLayout [Basic (works vehicle)/GiveTake/Priority/Signals/StopGo] <Basic>: "))
           (if (null lay) (setq lay "Basic"))))
  (setq road (ms-sw-o "road" nil))
  (if (null road)
    (progn (initget "S30 S40 S50 D40")
           (setq road (getkword "\nRoad [S30 (single, 30 mph or less)/S40/S50 (50 mph or more)/D40 (dual, 40 mph or less)] <S30>: "))
           (if (null road) (setq road "S30"))))
  (setq row (cond ((assoc road *ms-sw-roads*)) (T (car *ms-sw-roads*)))
        speed (ms-sw-n "speed" (float (car (nth 12 row))))
        ww (ms-sw-n "works" nil))
  (if (null ww)
    (progn (initget 6) (setq ww (getreal "\nWidth of the works area out from the kerb, m <2.5>: "))
           (if (null ww) (setq ww 2.5))))
  (setq s (ms-sw-n "S" (float (nth 8 row))) w (+ ww s)
        col (fix (ms-sw-n "col" (float (min 7 (max 1 (fix (+ w 0.999)))))))
        tl (ms-sw-n "T" (float (nth (1- col) (nth 5 row))))
        ncones (fix (ms-sw-n "N" (float (nth (1- col) (nth 6 row)))))
        nlights (fix (ms-sw-n "lights" (float (nth (1- col) (nth 7 row)))))
        d (ms-sw-n "D" (float (nth 4 row))) e (ms-sw-n "E" (float (nth 10 row)))
        lc (ms-sw-n "L" (ms-sw-lclear speed)) cc (ms-sw-n "C" (ms-sw-cclear speed))
        sz (fix (ms-sw-n "size" (float (nth 11 row))))
        veh (and (= lay "Basic") (/= (ms-sw-o "vehicle" "Yes") "No"))
        lamps (ms-sw-o "lamps" "Table") note (/= (ms-sw-o "note" "Yes") "No")
        two (/= lay "Basic") lname (if (and (= lay "Basic") (not veh)) "Basic layout" (cadr (assoc lay *ms-sw-layouts*))))
  (cond
    ((and two (= road "D40"))
     (princ "\nGive and take, priority signs, portable signals and Stop/Go boards are for single carriageway roads."))
    (T
     ;; the kerb beside the works: selected, or drawn now
     (setq z T)
     (while z
       (setq es (entsel "\nSelect the kerb beside the works or <Enter> to draw it: "))
       (cond ((null es) (setq z nil))
             ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE")) (setq kerb (car es) z nil))
             (T (princ "\nThe kerb must be a polyline or a line."))))
     (if (not kerb)
       (progn
         (setq z nil kerb (entlast))
         (vl-cmdf "_.pline")
         (while (not (zerop (getvar "cmdactive")))
           (princ "\nDraw the kerb [Arc/Halfwidth/Length/Undo]: ")
           (vl-cmdf pause)
           (if (not z) (progn (setq z T) (vl-cmdf "w" 0 0))))
         (if (eq kerb (entlast)) (setq kerb nil) (setq kerb (entlast) drawn T))))
     (if kerb
       (progn
         (setq *sw-segs* (ms-al-segs kerb) *sw-tot* (ms-al-chain *sw-segs* (float (length *sw-segs*))))
         (setq p1 (getpoint "\nPick one end of the works along the kerb: "))))
     (if p1 (setq p2 (getpoint p1 "\nPick the other end of the works: ")))
     (if p2 (setq pf (getpoint p2 "\nPick a point on the opposite kerb (the far side of the carriageway): ")))
     (if pf
       (progn
         (setq u1 (car (ms-lt-param *sw-segs* (ms-2d p1))) u2 (car (ms-lt-param *sw-segs* (ms-2d p2)))
               c1 (ms-al-chain *sw-segs* u1) c2 (ms-al-chain *sw-segs* u2)
               pr (ms-lt-param *sw-segs* (ms-2d pf))
               q (ms-lt-at *sw-segs* (car pr)) tg (ms-lt-dirat *sw-segs* (car pr))
               *sw-side* (if (> (- (* (cos tg) (- (cadr pf) (cadr q))) (* (sin tg) (- (car pf) (car q)))) 0) 1.0 -1.0)
               ;; traffic keeps left: the carriageway is on its right, the kerb on its left
               *sw-dir* (- *sw-side*)
               *sw-c0* (if (> *sw-dir* 0) (min c1 c2) (max c1 c2))
               *sw-rw* (/ (cadr pr) *sw-sc*)
               lw (/ (abs (- c2 c1)) *sw-sc*))
         (cond
           ((< lw 0.5) (princ "\nPick the two ends of the works further apart."))
           ((<= *sw-rw* w)
            (princ (strcat "\nThe carriageway (" (ms-sw-num *sw-rw*) " m) is no wider than the works and the safety zone ("
                           (ms-sw-num w) " m): pick the opposite kerb.")))
           (T
            (setvar "osmode" 0)
            (T_TM)
            ;; along the works direction from the start of the works: the works area
            ;; (with the vehicle in front of it), longways clearance, lead-in taper
            ;; the van's back is the clearance C before the working space (inset 0.6 m
            ;; in the works area), its front 0.3 m inside the works area; the barrier is
            ;; 0.5 m before the works area (and 0.5 m after it with traffic control)
            (setq inner (and (not two) (> ww 1.4) (> lw 1.4))
                  vr (- (if inner 0.6 0.0) cc)
                  a (if veh (- vr 5.6) 0.0) le (if two (+ lw 0.5) lw)
                  te (- a 0.5 lc)
                  ts (- te (if two w tl)) xe (+ le w)
                  taper (ms-sw-line ts 0.0 te w (if two (ms-sw-nsp ts 0.0 te w 1.2) ncones))
                  rest (append (cdr (ms-sw-line te w le w (ms-sw-nsp te w le w 9.0)))
                               (cdr (ms-sw-line le w xe 0.0 (ms-sw-nsp le w xe 0.0 1.2)))))
            ;; the works as the book draws them: the works area green with a red edge,
            ;; the working space, the vehicle
            (ms-sw-fill a lw 0.0 ww "RGB:150,200,150")
            (setvar "cecolor" "1")
            (ms-sw-area a lw 0.0 ww 0.12)
            (if inner (ms-sw-area 0.6 (- lw 0.6) 0.5 (- ww 0.5) 0.06))
            (setvar "cecolor" "BYLAYER")
            (if veh (ms-sw-van (- vr 5.3) (max 0.12 (/ (- ww 1.95) 2.0))))
            (ms-sw-barrier (- a 0.5) 0.0 w)
            (if two (ms-sw-barrier le 0.0 w))
            ;; cones, and lamps: on the lead-in taper as the table (every cone
            ;; for a 45 degree taper), along the works on roads of 40 mph and over
            (foreach p (append taper rest)
              (ms-sw-ins "T_TM" "Cone" nil (ms-sw-p (car p) (cadr p)) (ms-sw-f "T_TM" "Cone") 0.0))
            (setq lit nil)
            (cond ((= lamps "All") (setq lit (append taper rest)))
                  ((= lamps "Table")
                   (setq k (if two (if (> nlights 0) (length taper) 0) (min nlights (length taper))) i 0)
                   (while (< i k)
                     (setq lit (cons (nth (if (> k 1) (fix (+ 0.5 (* i (/ (1- (length taper)) (float (1- k)))))) 0) taper) lit)
                           i (1+ i)))
                   (if (>= speed 40) (setq lit (append lit rest)))))
            (if lit
              (progn
                (setvar "cecolor" "30")          ; an orange ring round each lit cone
                (foreach p lit (command "_.donut" (* 0.55 *sw-sc*) (* 0.75 *sw-sc*) (ms-sw-p (car p) (cadr p)) ""))
                (setvar "cecolor" "BYLAYER")))
            ;; keep right at the start and the end of the lead-in taper
            ;; keep right, facing the traffic, at the start and the end of the lead-in taper
            (setq f (ms-sw-sf "T_TM" "Directional Arrow"))
            (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p ts 0.0) f (ms-sw-in ts))
            (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p te (max 0.0 (- w 0.8))) f (ms-sw-in te))
            ;; signs for the traffic beside the works (near) and the opposing traffic (far)
            (setq far (/= road "D40"))
            (cond
              ((= lay "Basic")
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left" (- ts (/ d 2.0)) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (+ xe e) nil)
               (if far
                 (progn
                   (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
                   (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right" (+ xe (/ d 2.0)) T)
                   (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (- ts e) T))))
              ((= lay "GiveTake")
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left + Single file Traffic" (- ts (/ d 2.0)) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right + Single file Traffic" (+ xe (/ d 2.0)) T))
              ((= lay "Priority")
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left + Single file Traffic" (- ts (* d (/ 2.0 3.0))) nil)
               (ms-sw-sign "T_TM" "Giveway to oncoming vehicles" "GiveWay to Oncoming" (- ts (/ d 3.0)) nil)
               (ms-sw-sign "T_TM" "Giveway to oncoming vehicles" "GiveWay to Oncoming + End" (+ xe (/ d 3.0)) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (+ xe (/ d 3.0) e) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right + Single file Traffic" (+ xe (* d (/ 2.0 3.0))) T)
               (ms-sw-sign "T_TM" "Priority Over Oncoming Vehicles" "Priority Over On Coming Veh" (+ xe (/ d 3.0)) T)
               (ms-sw-sign "T_TM" "Priority Over Oncoming Vehicles" "Priority Over On Coming Veh + End" (- ts (/ d 3.0)) T)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (- ts (/ d 3.0) e) T))
              ((= lay "Signals")
               (setq wh (ms-sw-advance d 3))              ; Signals Ahead, Road Narrows, WAIT HERE
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
               (ms-sw-sign "T_Furniture" "Signals Ahead" nil (- ts (car wh)) nil)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left + Single file Traffic" (- ts (cadr wh)) nil)
               (ms-sw-sign "T_Temp" "Wait Here" "Red light" (- ts (caddr wh)) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (+ xe e) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
               (ms-sw-sign "T_Furniture" "Signals Ahead" nil (+ xe (car wh)) T)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right + Single file Traffic" (+ xe (cadr wh)) T)
               (ms-sw-sign "T_Temp" "Wait Here" "Red light" (+ xe (caddr wh)) T)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (- ts e) T)
               (ms-sw-signal a w nil)
               (ms-sw-signal lw *sw-rw* T))
              ;; page 61: as the signals, with a Stop/Go board for each approach
              ;; at the start of its taper and WAIT HERE (stop sign) before it
              ((= lay "StopGo")
               (setq wh (ms-sw-advance d 2))               ; Road Narrows, WAIT HERE
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left + Single file Traffic" (- ts (car wh)) nil)
               (ms-sw-sign "T_Temp" "Wait Here" "Stop sign" (- ts (cadr wh)) nil)
               (ms-sw-sign "T_Temp" "Stop Board" nil (- ts 1.0) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (+ xe e) nil)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
               (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right + Single file Traffic" (+ xe (car wh)) T)
               (ms-sw-sign "T_Temp" "Wait Here" "Stop sign" (+ xe (cadr wh)) T)
               (ms-sw-sign "T_Temp" "Stop Board" nil (+ xe 1.0) T)
               (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (- ts e) T)))
            ;; what the Code limits
            (setq np (- xe ts))
            (cond ((and (= lay "GiveTake") (> speed 30))
                   (setq warn (cons "Give and take is only for roads with a speed limit of 30 mph or less." warn)))
                  ((and (= lay "GiveTake") (> np 50.0))
                   (setq warn (cons (strcat "The coned area is " (ms-sw-num (atof (rtos np 2 1))) " m long: give and take allows 50 m at most.") warn)))
                  ((and (= lay "Priority") (> np 80.0))
                   (setq warn (cons (strcat "The coned area is " (ms-sw-num (atof (rtos np 2 1))) " m long: priority signs allow 80 m at most.") warn)))
                  ((and (= lay "Signals") (> (+ np (* 2 (caddr wh))) 300.0))
                   (setq warn (cons "The WAIT HERE signs are more than 300 m apart." warn)))
                  ((and (= lay "StopGo") (> np 500.0))
                   (setq warn (cons (strcat "The coned area is " (ms-sw-num (atof (rtos np 2 1)))
                                            " m long: Stop/Go boards are for 500 m at most (page 60).") warn)))
                  ((and (= lay "StopGo") (> (+ np 2.0) 200.0))
                   (setq warn (cons "The boards are more than 200 m apart: remotely controlled boards are not allowed, use manual boards within their flow limit (page 60)." warn))))
            (if (and drawn (or (< (+ *sw-c0* (* *sw-dir* (- ts d) *sw-sc*)) 0) (> (+ *sw-c0* (* *sw-dir* (- ts d) *sw-sc*)) *sw-tot*)
                               (< (+ *sw-c0* (* *sw-dir* (+ xe d) *sw-sc*)) 0) (> (+ *sw-c0* (* *sw-dir* (+ xe d) *sw-sc*)) *sw-tot*)))
              (setq warn (cons "The signs run past the ends of the kerb: they follow its end directions." warn)))
            (setq txt (list (strcat (strcase lname) " (Safety at Street Works and Road Works, 2013)")
                            (strcat (cadr row) ", " (itoa (fix speed)) " mph")
                            (strcat "D " (ms-sw-num d) " m, "
                                    (if two (strcat "taper 45 deg (" (ms-sw-num w) " m)")
                                            (strcat "T " (ms-sw-num tl) " m with " (itoa ncones) " cones"))
                                    ", L " (ms-sw-num lc) " m, S " (ms-sw-num s) " m, "
                                    (if (or (= lay "GiveTake")) "" (strcat "E " (ms-sw-num e) " m, "))
                                    (if veh (strcat "C " (ms-sw-num cc) " m, ") "")
                                    "signs " (itoa sz) " mm minimum"
                                    (if (> *sw-pct* 0) (strcat " (drawn at " (ms-sw-num *sw-pct*) "%)") ""))
                            (strcat "Works " (ms-sw-num (atof (rtos lw 2 1))) " m long, " (ms-sw-num ww) " m wide; carriageway "
                                    (ms-sw-num (atof (rtos *sw-rw* 2 1))) " m, "
                                    (ms-sw-num (atof (rtos (- *sw-rw* w) 2 1))) " m left past the works")))
            (if (= lay "StopGo")
              (setq txt (append txt
                                (list (strcat "Stop/Go: coned area " (ms-sw-num (atof (rtos np 2 1))) " m; manual boards up to "
                                              (itoa (ms-sg-flow np)) " veh/h two-way; remote boards 200 m apart at most, "
                                              "daylight only, under 850 veh/h (page 60)")))))
            (if note
              (progn
                (setq pt (getpoint "\nPick where the note goes <none>: "))
                (if pt
                  (progn
                    (setq th (ms-label-setup))
                    (T_TM)
                    (command "_.mtext" pt "_H" th "_J" "_TL" "_W" (* 70 th)
                             (ms-tab-join txt "\\P") "")))))
            (princ (strcat "\n" lname ": " (itoa (length (append taper rest))) " cones, " (itoa (length lit)) " lamps, "
                           (itoa *sw-signs*) " signs."))
            (foreach t1 txt (princ (strcat "\n  " t1)))
            (foreach w1 (reverse warn) (princ (strcat "\nCHECK: " w1)))))))))
  (oldback))

;;; --------------------------------------------------------------------------
;;;  Dual carriageways of 40 mph or less (pages 41 and 42 of the book): a lane
;;;  closure along the nearside kerb, the carriageway out to the central reserve.
;;;    Right  works in the right lane, beside the central reserve (page 41)
;;;    Left   works in the left lane, traffic first merged left past a guide
;;;           island in the right lane, then moved right past the works (page 42)
;;;  Sizes from the table's dual carriageway row. Options in *MS-SW-OPTS*.
;;; --------------------------------------------------------------------------
(defun ms-dw-cones (pts / f)
  (setq f (ms-sw-f "T_TM" "Cone"))
  (foreach p pts (ms-sw-ins "T_TM" "Cone" nil (ms-sw-p (car p) (cadr p)) f 0.0)))
;; the cones a taper of n has lit, spread along it as the table's number
(defun ms-dw-lit (taper n / k i out)
  (setq k (min n (length taper)) i 0)
  (while (< i k)
    (setq out (cons (nth (if (> k 1) (fix (+ 0.5 (* i (/ (1- (length taper)) (float (1- k)))))) 0) taper) out) i (1+ i)))
  out)
;; the signs for the traffic, on the verge and the central reserve alike
(defun ms-dw-signs (cw ts xe d e st)
  (foreach o (list (list -0.5 nil) (list (+ cw 0.5) T))
    (ms-sw-sign-at "T_TM" "Road Works Ahead" "Road Works" (- ts d) (car o) (cadr o) nil (ms-sw-yds d))
    (ms-sw-sign-at "T_TM" "Temporary Lane Availability" st (- ts (* d (/ 2.0 3.0))) (car o) (cadr o) nil
                   (ms-sw-yds (* d (/ 2.0 3.0))))
    (ms-sw-sign-at "T_TM" "Temporary Lane Availability" st (- ts (/ d 3.0)) (car o) (cadr o) nil
                   (ms-sw-yds (/ d 3.0)))
    (ms-sw-sign-at "T_TM" "Road Works Ahead" "Road Works + End" (+ xe e) (car o) (cadr o) nil nil)))

(defun c:MSDualWorks (/ lay row speed ww s w col tl ncones nlights d e lc sz lamps note es kerb z drawn
                        p1 p2 pf u1 u2 c1 c2 pr q tg lw cw ln a te ts xe oc taper rest isl itaper i0 i1 i3
                        lit f k warn txt th pt lname n1)
  (oldstuff) (ms-kerb-snaps)
  (setq *ms-sw-o* *MS-SW-OPTS* *MS-SW-OPTS* nil *sw-sc* (ms-scale) *sw-count* 0 *sw-signs* 0
        *sw-pct* (ms-sw-n "signpct" 0.0))
  (setq lay (ms-sw-o "layout" nil))
  (if (not (member lay '("Right" "Left")))
    (progn (initget "Right Left")
           (setq lay (getkword "\nWorks in the [Right lane (beside the central reserve)/Left lane] <Right>: "))
           (if (null lay) (setq lay "Right"))))
  (setq row (assoc "D40" *ms-sw-roads*)
        speed (ms-sw-n "speed" 40.0)
        ww (ms-sw-n "works" nil))
  (if (null ww)
    (progn (initget 6) (setq ww (getreal (strcat "\nWidth of the works area out from the "
                                                 (if (= lay "Right") "central reserve" "kerb") ", m <2.5>: ")))
           (if (null ww) (setq ww 2.5))))
  (setq s (ms-sw-n "S" (float (nth 8 row))) w (+ ww s)
        col (fix (ms-sw-n "col" (float (min 7 (max 1 (fix (+ w 0.999)))))))
        tl (ms-sw-n "T" (float (nth (1- col) (nth 5 row))))
        ncones (fix (ms-sw-n "N" (float (nth (1- col) (nth 6 row)))))
        nlights (fix (ms-sw-n "lights" (float (nth (1- col) (nth 7 row)))))
        d (ms-sw-n "D" 275.0) e (ms-sw-n "E" (float (nth 10 row)))
        lc (ms-sw-n "L" (ms-sw-lclear speed))
        sz (fix (ms-sw-n "size" (float (nth 11 row))))
        lamps (ms-sw-o "lamps" "Table") note (/= (ms-sw-o "note" "Yes") "No")
        lname (if (= lay "Right") "Dual carriageway, works in the right lane"
                                  "Dual carriageway, works in the left lane"))
  ;; the nearside kerb: selected, or drawn now
  (setq z T)
  (while z
    (setq es (entsel "\nSelect the nearside kerb (the left of the traffic) or <Enter> to draw it: "))
    (cond ((null es) (setq z nil))
          ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE")) (setq kerb (car es) z nil))
          (T (princ "\nThe kerb must be a polyline or a line."))))
  (if (not kerb)
    (progn
      (setq z nil kerb (entlast))
      (vl-cmdf "_.pline")
      (while (not (zerop (getvar "cmdactive")))
        (princ "\nDraw the kerb [Arc/Halfwidth/Length/Undo]: ")
        (vl-cmdf pause)
        (if (not z) (progn (setq z T) (vl-cmdf "w" 0 0))))
      (if (eq kerb (entlast)) (setq kerb nil) (setq kerb (entlast) drawn T))))
  (if kerb
    (progn
      (setq *sw-segs* (ms-al-segs kerb) *sw-tot* (ms-al-chain *sw-segs* (float (length *sw-segs*))))
      (setq p1 (getpoint "\nPick one end of the works along the kerb: "))))
  (if p1 (setq p2 (getpoint p1 "\nPick the other end of the works: ")))
  (if p2 (setq pf (getpoint p2 "\nPick a point on the central reserve kerb (the far side of the carriageway): ")))
  (if pf
    (progn
      (setq u1 (car (ms-lt-param *sw-segs* (ms-2d p1))) u2 (car (ms-lt-param *sw-segs* (ms-2d p2)))
            c1 (ms-al-chain *sw-segs* u1) c2 (ms-al-chain *sw-segs* u2)
            pr (ms-lt-param *sw-segs* (ms-2d pf))
            q (ms-lt-at *sw-segs* (car pr)) tg (ms-lt-dirat *sw-segs* (car pr))
            *sw-side* (if (> (- (* (cos tg) (- (cadr pf) (cadr q))) (* (sin tg) (- (car pf) (car q)))) 0) 1.0 -1.0)
            *sw-dir* (- *sw-side*)
            *sw-c0* (if (> *sw-dir* 0) (min c1 c2) (max c1 c2))
            *sw-rw* (/ (cadr pr) *sw-sc*) cw *sw-rw* ln (/ cw 2.0)
            lw (/ (abs (- c2 c1)) *sw-sc*))
      (cond
        ((< lw 0.5) (princ "\nPick the two ends of the works further apart."))
        ((<= cw (+ w 2.0))
         (princ (strcat "\nThe carriageway (" (ms-sw-num cw) " m) leaves too little room past the works and the safety zone ("
                        (ms-sw-num w) " m): pick the central reserve kerb.")))
        (T
         (setvar "osmode" 0)
         (T_TM)
         ;; along the works from their start: barrier 0.5 m before them, the
         ;; longways clearance L, the lead-in taper T; the exit taper at 45 degrees
         (setq a 0.0 te (- a 0.5 lc) ts (- te tl) xe (+ lw w)
               oc (if (= lay "Right") (- cw w) w))
         (if (= lay "Right")
           (setq taper (ms-sw-line ts cw te oc ncones)
                 rest (append (cdr (ms-sw-line te oc lw oc (ms-sw-nsp te oc lw oc 9.0)))
                              (cdr (ms-sw-line lw oc xe cw (ms-sw-nsp lw oc xe cw 1.2)))))
           (setq taper (ms-sw-line ts 0.0 te oc ncones)
                 rest (append (cdr (ms-sw-line te oc lw oc (ms-sw-nsp te oc lw oc 9.0)))
                              (cdr (ms-sw-line lw oc xe 0.0 (ms-sw-nsp lw oc xe 0.0 1.2))))
                 ;; the guide island in the right lane: a taper T out from the central
                 ;; reserve to the lane line, 100 m along it, and back over T as the
                 ;; traffic moves right past the works
                 i1 (- ts 100.0) i0 (- i1 tl) i3 (+ ts tl)
                 itaper (ms-sw-line i0 cw i1 ln ncones)
                 isl (append (cdr (ms-sw-line i1 ln ts ln (ms-sw-nsp i1 ln ts ln 9.0)))
                             (cdr (ms-sw-line ts ln i3 cw (ms-sw-nsp ts ln i3 cw 9.0))))))
         ;; the works area, green with a red edge
         (if (= lay "Right")
           (progn (ms-sw-fill a lw (- cw ww) cw "RGB:150,200,150")
                  (setvar "cecolor" "1") (ms-sw-area a lw (- cw ww) cw 0.12))
           (progn (ms-sw-fill a lw 0.0 ww "RGB:150,200,150")
                  (setvar "cecolor" "1") (ms-sw-area a lw 0.0 ww 0.12)))
         (setvar "cecolor" "BYLAYER")
         (if (= lay "Right") (ms-sw-barrier (- a 0.5) oc cw) (ms-sw-barrier (- a 0.5) 0.0 oc))
         (if itaper (ms-sw-barrier (+ i1 0.5) ln cw))
         (ms-dw-cones (append itaper isl taper rest))
         ;; lamps: each taper as the table, along the works and the island at 40 mph
         (setq lit nil)
         (cond ((= lamps "All") (setq lit (append itaper isl taper rest)))
               ((= lamps "Table")
                (setq lit (append (ms-dw-lit itaper nlights) (ms-dw-lit taper nlights)))
                (if (>= speed 40) (setq lit (append lit isl rest)))))
         (if lit
           (progn
             (setvar "cecolor" "30")
             (foreach p lit (command "_.donut" (* 0.55 *sw-sc*) (* 0.75 *sw-sc*) (ms-sw-p (car p) (cadr p)) ""))
             (setvar "cecolor" "BYLAYER")))
         ;; keep left (past the works in the right lane, or the guide island) and
         ;; keep right (past the works in the left lane), facing the traffic
         (setq f (ms-sw-sf "T_TM" "Directional Arrow"))
         (if (= lay "Right")
           (progn
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Left" (ms-sw-p ts cw) f (ms-sw-in ts))
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Left" (ms-sw-p te (+ oc 0.8)) f (ms-sw-in te)))
           (progn
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Left" (ms-sw-p i0 cw) f (ms-sw-in i0))
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Left" (ms-sw-p i1 (+ ln 0.8)) f (ms-sw-in i1))
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p ts 0.0) f (ms-sw-in ts))
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p te (- oc 0.8)) f (ms-sw-in te))))
         ;; the signs, from the start of the first taper
         (setq n1 (if i0 i0 ts))
         (ms-dw-signs cw n1 xe d e (if (= lay "Right") "Right lane closed" "Left lane closed"))
         ;; what to check
         (if (< (- cw w) 3.0)
           (setq warn (cons (strcat (ms-sw-num (atof (rtos (- cw w) 2 1))) " m is left for the traffic past the works: see the book's page 52.") warn)))
         (if (and itaper (< ln 3.0))
           (setq warn (cons (strcat (ms-sw-num (atof (rtos ln 2 1))) " m is left for the traffic past the guide island.") warn)))
         (if (> speed 40) (setq warn (cons "The book's dual carriageway layouts are for 40 mph or less." warn)))
         (if (and drawn (or (< (+ *sw-c0* (* *sw-dir* (- n1 d) *sw-sc*)) 0) (> (+ *sw-c0* (* *sw-dir* (+ xe e) *sw-sc*)) *sw-tot*)))
           (setq warn (cons "The signs run past the ends of the kerb: they follow its end directions." warn)))
         (setq txt (list (strcat (strcase lname) " (Safety at Street Works and Road Works, 2013)")
                         (strcat (cadr row) ", " (itoa (fix speed)) " mph")
                         (strcat "D " (ms-sw-num d) " m, T " (ms-sw-num tl) " m with " (itoa ncones) " cones, L "
                                 (ms-sw-num lc) " m, S " (ms-sw-num s) " m, E " (ms-sw-num e) " m, "
                                 (if itaper "guide island 100 m, " "")
                                 "signs " (itoa sz) " mm minimum"
                                 (if (> *sw-pct* 0) (strcat " (drawn at " (ms-sw-num *sw-pct*) "%)") ""))
                         (strcat "Works " (ms-sw-num (atof (rtos lw 2 1))) " m long, " (ms-sw-num ww) " m wide; carriageway "
                                 (ms-sw-num (atof (rtos cw 2 1))) " m, "
                                 (ms-sw-num (atof (rtos (- cw w) 2 1))) " m left past the works")))
         (if note
           (progn
             (setq pt (getpoint "\nPick where the note goes <none>: "))
             (if pt
               (progn
                 (setq th (ms-label-setup))
                 (T_TM)
                 (command "_.mtext" pt "_H" th "_J" "_TL" "_W" (* 70 th) (ms-tab-join txt "\\P") "")))))
         (princ (strcat "\n" lname ": " (itoa (length (append itaper isl taper rest))) " cones, " (itoa (length lit))
                        " lamps, " (itoa *sw-signs*) " signs."))
         (foreach t1 txt (princ (strcat "\n  " t1)))
         (foreach w1 (reverse warn) (princ (strcat "\nCHECK: " w1)))))))
  (oldback))

;;; --------------------------------------------------------------------------
;;;  2-way shuttle works with a pedestrian crossing (ARTSM Guidance on the Use
;;;  of Portable Signals, section 14, page 33): portable signals at each end of
;;;  the works, two for each approach, and a signalled crossing between barriers
;;;  at the start (Start) or the end (End) of the coned area. Sizes as the other
;;;  layouts, from Safety at Street Works. Options in *MS-SW-OPTS*.
;;; --------------------------------------------------------------------------
;; a portable signal head on a pole: the primary, or the secondary (Msec), for
;; the traffic beside the works or the opposing traffic (far)
(defun ms-sh-signal (cc o far sec / nv p)
  (setq nv (ms-sw-in cc) p (ms-sw-p cc o))
  (ms-sw-ins "T_Signals" "Mpole" "Standard Pole" p (ms-sw-f "T_Signals" "Mpole") 0.0)
  (if sec
    (ms-sw-ins "T_Signals" "Msec" "S- F Green" p (ms-sw-f "T_Signals" "Msec") (if far nv (+ nv pi)))
    (ms-sw-ins "T_Signals" "Mpri" "P- F Green" p (ms-sw-f "T_Signals" "Mpri") (if far nv (+ nv pi)))))
;; a pedestrian pole behind a kerb (far: the far kerb): the head facing the people
;; on the other side of the road, and the push button for those waiting here,
;; bd metres along the kerb from the pole
(defun ms-sh-ped (cc far bd / nv o r)
  (setq nv (ms-sw-in cc) o (if far (+ *sw-rw* 0.5) -0.5)
        r (if far (- nv (/ pi 2)) (+ nv (/ pi 2))))
  (ms-sw-ins "T_Signals" "Mpole" "Standard Pole" (ms-sw-p cc o) (ms-sw-f "T_Signals" "Mpole") 0.0)
  (ms-sw-ins "T_Signals" "Mped" "Far sided Ped" (ms-sw-p cc o) (ms-sw-f "T_Signals" "Mped") (+ r pi))
  (ms-sw-ins "T_Signals" "Mpbu" "Tactile Motor - NO" (ms-sw-p (+ cc bd) o) (ms-sw-f "T_Signals" "Mpbu") r))

(defun c:MSShuttleWorks (/ ped two clr dc wn wf dims sp1 sp2 st pw pd pn pfw ar ths lay road row speed ww s w col nlights d e lc sz lamps note adv cw wt es kerb z drawn
                           p1 p2 pf u1 u2 c1 c2 pr q tg lw a te ts xe e0 cx1 cx2 taper rest lit f k warn txt th pt
                           lname np)
  (oldstuff) (ms-kerb-snaps)
  (setq *ms-sw-o* *MS-SW-OPTS* *MS-SW-OPTS* nil *sw-sc* (ms-scale) *sw-count* 0 *sw-signs* 0
        *sw-pct* (ms-sw-n "signpct" 0.0))
  (setq lay (ms-sw-o "layout" nil))
  (cond (*ms-sh-plain*
         (if (not (member lay '("One" "Two" "Side" "Multi")))
           (progn (initget "One Two Side Multi")
                  (setq lay (getkword "\nShuttle works [One signal per approach/Two/Side road (unsignalled)/Multi-phase (signalled side road)] <One>: "))
                  (if (null lay) (setq lay "One")))))
        ((not (member lay '("Start" "End")))
         (initget "Start End")
         (setq lay (getkword "\nPedestrian crossing at the [Start of the works/End] <Start>: "))
         (if (null lay) (setq lay "Start"))))
  (setq ped (member lay '("Start" "End")) two (or ped (= lay "Two")))
  (setq road (ms-sw-o "road" "S30"))
  (if (not (member road '("S30" "S40" "S50"))) (setq road "S30"))
  (setq row (assoc road *ms-sw-roads*)
        speed (ms-sw-n "speed" (float (car (nth 12 row))))
        ww (ms-sw-n "works" nil))
  (if (null ww)
    (progn (initget 6) (setq ww (getreal "\nWidth of the works area out from the kerb, m <2.5>: "))
           (if (null ww) (setq ww 2.5))))
  (setq s (ms-sw-n "S" (float (nth 8 row))) w (+ ww s)
        col (fix (ms-sw-n "col" (float (min 7 (max 1 (fix (+ w 0.999)))))))
        nlights (fix (ms-sw-n "lights" (float (nth (1- col) (nth 7 row)))))
        d (ms-sw-n "D" (float (nth 4 row))) e (ms-sw-n "E" (float (nth 10 row)))
        lc (ms-sw-n "L" (ms-sw-lclear speed))
        sz (fix (ms-sw-n "size" (float (nth 11 row))))
        cw (ms-sw-n "W" 3.5) wt (ms-sw-n "wait" 3.0)
        lamps (ms-sw-o "lamps" "Table") note (/= (ms-sw-o "note" "Yes") "No")
        adv (/= (ms-sw-o "advance" "Yes") "No") clr (/= (ms-sw-o "clear" "Yes") "No")
        lname (cond (ped "2-way shuttle works with a pedestrian crossing")
                    ((= lay "Side") "2-way shuttle works with a side road")
                    ((= lay "Multi") "Multi-phase signals with a side road (3-way control)")
                    (T "2-way shuttle works")))
  ;; the kerb beside the works: selected, or drawn now
  (setq z T)
  (while z
    (setq es (entsel "\nSelect the kerb beside the works or <Enter> to draw it: "))
    (cond ((null es) (setq z nil))
          ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE")) (setq kerb (car es) z nil))
          (T (princ "\nThe kerb must be a polyline or a line."))))
  (if (not kerb)
    (progn
      (setq z nil kerb (entlast))
      (vl-cmdf "_.pline")
      (while (not (zerop (getvar "cmdactive")))
        (princ "\nDraw the kerb [Arc/Halfwidth/Length/Undo]: ")
        (vl-cmdf pause)
        (if (not z) (progn (setq z T) (vl-cmdf "w" 0 0))))
      (if (eq kerb (entlast)) (setq kerb nil) (setq kerb (entlast) drawn T))))
  (if kerb
    (progn
      (setq *sw-segs* (ms-al-segs kerb) *sw-tot* (ms-al-chain *sw-segs* (float (length *sw-segs*))))
      (setq p1 (getpoint "\nPick one end of the works along the kerb: "))))
  (if p1 (setq p2 (getpoint p1 "\nPick the other end of the works: ")))
  (if p2 (setq pf (getpoint p2 "\nPick a point on the opposite kerb (the far side of the carriageway): ")))
  (if pf
    (progn
      (setq u1 (car (ms-lt-param *sw-segs* (ms-2d p1))) u2 (car (ms-lt-param *sw-segs* (ms-2d p2)))
            c1 (ms-al-chain *sw-segs* u1) c2 (ms-al-chain *sw-segs* u2)
            pr (ms-lt-param *sw-segs* (ms-2d pf))
            q (ms-lt-at *sw-segs* (car pr)) tg (ms-lt-dirat *sw-segs* (car pr))
            *sw-side* (if (> (- (* (cos tg) (- (cadr pf) (cadr q))) (* (sin tg) (- (car pf) (car q)))) 0) 1.0 -1.0)
            *sw-dir* (- *sw-side*)
            *sw-c0* (if (> *sw-dir* 0) (min c1 c2) (max c1 c2))
            *sw-rw* (/ (cadr pr) *sw-sc*)
            lw (/ (abs (- c2 c1)) *sw-sc*))
      (cond
        ((< lw 0.5) (princ "\nPick the two ends of the works further apart."))
        ((<= *sw-rw* w)
         (princ (strcat "\nThe carriageway (" (ms-sw-num *sw-rw*) " m) is no wider than the works and the safety zone ("
                        (ms-sw-num w) " m): pick the opposite kerb.")))
        (T
         (setvar "osmode" 0)
         (T_TM)
         ;; along the works from their start. Start: lead-in taper at 45 degrees,
         ;; the crossing between barriers, the longways clearance L, the works, a
         ;; barrier 0.5 m after them and the exit taper. End: lead-in taper, L, a
         ;; barrier 0.5 m before the works, the works, L, the crossing, exit taper.
         (setq a 0.0)
         (cond ((not ped) (setq te (- a lc) ts (- te w) e0 (+ lw 0.5) xe (+ e0 w)))
               ((= lay "Start")
                (setq cx2 (- a 0.5 lc) cx1 (- cx2 cw) te cx1 ts (- te w) e0 (+ lw 0.5) xe (+ e0 w)))
               (T (setq te (- a 0.5 lc) ts (- te w) cx1 (+ lw 0.5 lc) cx2 (+ cx1 cw) e0 cx2 xe (+ e0 w))))
         (setq taper (ms-sw-line ts 0.0 te w (ms-sw-nsp ts 0.0 te w 1.2))
               rest (append (cdr (ms-sw-line te w e0 w (ms-sw-nsp te w e0 w 9.0)))
                            (cdr (ms-sw-line e0 w xe 0.0 (ms-sw-nsp e0 w xe 0.0 1.2)))))
         ;; the crossing (clear, notionally designated), the works area
         (if ped (ms-sw-fill cx1 cx2 0.0 *sw-rw* "RGB:178,210,185"))
         (ms-sw-fill a lw 0.0 ww "RGB:150,200,150")
         (setvar "cecolor" "1")
         (ms-sw-area a lw 0.0 ww 0.12)
         (setvar "cecolor" "BYLAYER")
         ;; barriers either side of the crossing, and between the works and the lane
         (if ped (progn (ms-sw-barrier cx1 0.0 w) (ms-sw-barrier cx2 0.0 w)))
         (if (/= lay "End") (ms-sw-barrier e0 0.0 w) (ms-sw-barrier (- a 0.5) 0.0 w))
         ;; cones and lamps
         (ms-dw-cones (append taper rest))
         (setq lit nil)
         (cond ((= lamps "All") (setq lit (append taper rest)))
               ((= lamps "Table")
                (if (> nlights 0) (setq lit taper))
                (if (>= speed 40) (setq lit (append lit rest)))))
         (if lit
           (progn
             (setvar "cecolor" "30")
             (foreach p lit (command "_.donut" (* 0.55 *sw-sc*) (* 0.75 *sw-sc*) (ms-sw-p (car p) (cadr p)) ""))
             (setvar "cecolor" "BYLAYER")))
         ;; keep right at the start and the end of the lead-in taper
         (setq f (ms-sw-sf "T_TM" "Directional Arrow"))
         (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p ts 0.0) f (ms-sw-in ts))
         (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p te (max 0.0 (- w 0.8))) f (ms-sw-in te))
         ;; two signals for each approach: the traffic beside the works stops at the
         ;; start of the lead-in taper, the opposing traffic at the end of the exit taper
         ;; (one for each approach on page 17 without a crossing, unless Two)
         (ms-sh-signal (- ts 1.0) -0.5 nil nil)
         (ms-sh-signal (+ xe 1.0) (+ *sw-rw* 0.5) T nil)
         (if two
           (progn (ms-sh-signal (+ ts (/ w 2.0)) (+ *sw-rw* 0.5) nil T)
                  (ms-sh-signal (+ e0 0.5) (max 0.3 (- w 0.5)) T T)))
         ;; the pedestrian signals and push buttons, one at each end of the crossing
         (if ped
           (progn (ms-sh-ped (+ cx1 (min 0.5 (/ cw 4.0))) nil (min 0.8 (/ cw 3.0)))
                  (ms-sh-ped (- cx2 (min 0.5 (/ cw 4.0))) T (- (min 0.8 (/ cw 3.0))))))
         ;; WAIT HERE before each signal (3-way control for multi-phase), and the advance signs
         (if (= lay "Multi")
           (progn (ms-sw-sign "T_Temp" "Junction Control Wait Here" "3-way" (- ts 1.0 wt) nil)
                  (ms-sw-sign "T_Temp" "Junction Control Wait Here" "3-way" (+ xe 1.0 wt) T))
           (progn (ms-sw-sign "T_Temp" "Wait Here" "Red light" (- ts 1.0 wt) nil)
                  (ms-sw-sign "T_Temp" "Wait Here" "Red light" (+ xe 1.0 wt) T)))
         (cond
           ((and adv (= lay "Side"))
            ;; page 21: Road Works, Signals Ahead, Joining traffic not signal
            ;; controlled (7022) and Road Narrows, for both approaches
            (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
            (ms-sw-sign "T_Furniture" "Signals Ahead" nil (- ts (* d 0.75)) nil)
            (ms-sw-sign "T_Temp" "Joining Traffic Not Signal Controlled" nil (- ts (* d 0.5)) nil)
            (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left + Single file Traffic" (- ts (* d 0.25)) nil)
            (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (+ xe e) nil)
            (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
            (ms-sw-sign "T_Furniture" "Signals Ahead" nil (+ xe (* d 0.75)) T)
            (ms-sw-sign "T_Temp" "Joining Traffic Not Signal Controlled" nil (+ xe (* d 0.5)) T)
            (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right + Single file Traffic" (+ xe (* d 0.25)) T)
            (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (- ts e) T))
           (adv
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
             (ms-sw-sign "T_Furniture" "Signals Ahead" nil (- ts (* d (/ 2.0 3.0))) nil)
             (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left + Single file Traffic" (- ts (/ d 3.0)) nil)
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (+ xe e) nil)
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
             (ms-sw-sign "T_Furniture" "Signals Ahead" nil (+ xe (* d (/ 2.0 3.0))) T)
             (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right + Single file Traffic" (+ xe (/ d 3.0)) T)
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (- ts e) T)))
         ;; page 17: the all red clearance distance between the WAIT HERE signs and
         ;; the datum distances to a datum point about the middle of the works
         (setq wn (- ts 1.0 wt) wf (+ xe 1.0 wt) dc (/ lw 2.0))
         (if (and (not ped) clr)
           (progn
             (setq dims (ms-sh-dims wn wf dc (/ (+ w *sw-rw*) 2.0)))))
         (setq ar (- wf wn))
         ;; the side road (sections 11 and 12): where its traffic stops at its
         ;; left kerb, and a point up it for the direction it comes from
         (if (member lay '("Side" "Multi"))
           (progn
             (setq sp1 (getpoint (if (= lay "Side")
                                   "\nPick where the side road meets the main road, at its traffic's left kerb: "
                                   "\nPick where the side road's traffic stops, at its left kerb: ")))
             (if sp1 (setq sp2 (getpoint sp1 (if (= lay "Side") "\nPick where the Road Works sign goes up the side road: "
                                                 "\nPick a point further up the side road: "))))
             (if sp2
               (progn
                 (setq st (angle (ms-2d sp2) (ms-2d sp1)))
                 (if (= lay "Side")
                   (progn
                     ;; page 21: 7021 at the junction and Road Works (7001) up the side road
                     (ms-sign-pt "T_Temp" "Traffic Under Signal Control" nil (ms-2d sp1) st)
                     (ms-sign-pt "T_Temp" "Road Works Temporary" "No plate" (ms-2d sp2) st))
                   (progn
                     ;; page 25: the side road's signal at its stop point, 3-way WAIT HERE before it
                     (ms-sw-ins "T_Signals" "Mpole" "Standard Pole" (ms-2d sp1) (ms-sw-f "T_Signals" "Mpole") 0.0)
                     (ms-sw-ins "T_Signals" "Mpri" "P- F Green" (ms-2d sp1) (ms-sw-f "T_Signals" "Mpri") (+ st (/ pi 2)))
                     (setq pw (polar (ms-2d sp1) (+ st pi) (* wt *sw-sc*)))
                     (ms-sign-pt "T_Temp" "Junction Control Wait Here" "3-way" pw st)
                     ;; the all red clearance is the longest WAIT HERE to WAIT HERE
                     (setq pn (ms-sw-p wn -0.5) pfw (ms-sw-p wf (+ *sw-rw* 0.5)) pd (ms-sw-p dc (/ (+ w *sw-rw*) 2.0))
                           ar (max ar (/ (distance pw pn) *sw-sc*) (/ (distance pw pfw) *sw-sc*)))
                     (if clr
                       (progn
                         (setq ths (* 0.6 (ms-label-setup)))
                         (T_TM)
                         (ms-sh-sdim pw pd (strcat "Datum distance 3  " (ms-sw-num (atof (rtos (/ (distance pw pd) *sw-sc*) 2 1))) " m") ths)))))))))
         ;; what the guidance asks
         (setq np (- xe ts))
         (if (and ped (> speed 30))
           (setq warn (cons "Portable pedestrian facilities should only be used at 30 mph (ARTSM 14.4): consider a TTRO." warn)))
         (if (and ped (or (< cw 2.4) (> cw 10.0)))
           (setq warn (cons "The crossing should be 2.4 m to 10 m wide, typically 3 to 4 m (ARTSM 14.10)." warn)))
         (if (and ped (> (if (= lay "Start") (- cx1 ts -1.0) (- xe cx2 -1.0)) 15.0))
           (setq warn (cons "The crossing is more than 15 m from the primary signal (ARTSM 14.7)." warn)))
         (if (< wt 3.0) (setq warn (cons "The WAIT HERE signs should be at least 3 m before the signals." warn)))
         (if (> (+ np (* 2 wt)) 300.0) (setq warn (cons "The WAIT HERE signs are more than 300 m apart." warn)))
         (if (and drawn adv (or (< (+ *sw-c0* (* *sw-dir* (- ts d) *sw-sc*)) 0) (> (+ *sw-c0* (* *sw-dir* (+ xe d) *sw-sc*)) *sw-tot*)))
           (setq warn (cons "The signs run past the ends of the kerb: they follow its end directions." warn)))
         (setq txt (list (strcat (strcase lname) " (ARTSM Guidance on the Use of Portable Signals, section "
                                 (cond (ped "14)") ((= lay "Side") "11)") ((= lay "Multi") "12)") (T "10)")))
                         (strcat (cadr row) ", " (itoa (fix speed)) " mph; "
                                 (if ped
                                   (strcat "crossing at the " (if (= lay "Start") "start" "end") " of the works, W "
                                           (ms-sw-num cw) " m, P " (ms-sw-num (atof (rtos *sw-rw* 2 1))) " m")
                                   (strcat (if two "two signals" "one signal") " for each approach; all red clearance "
                                           (ms-sw-num (atof (rtos ar 2 1))) " m, datum distances "
                                           (ms-sw-num (atof (rtos (- dc wn) 2 1))) " m and "
                                           (ms-sw-num (atof (rtos (- wf dc) 2 1))) " m"
                                           (if pw (strcat " and " (ms-sw-num (atof (rtos (/ (distance pw pd) *sw-sc*) 2 1))) " m") ""))))
                         (strcat (if adv (strcat "D " (ms-sw-num d) " m, ") "") "tapers 45 deg (" (ms-sw-num w) " m), L "
                                 (ms-sw-num lc) " m, S " (ms-sw-num s) " m, " (if adv (strcat "E " (ms-sw-num e) " m, ") "")
                                 "WAIT HERE " (ms-sw-num wt) " m before the signals, signs " (itoa sz) " mm minimum"
                                 (if (> *sw-pct* 0) (strcat " (drawn at " (ms-sw-num *sw-pct*) "%)") ""))
                         (strcat "Works " (ms-sw-num (atof (rtos lw 2 1))) " m long, " (ms-sw-num ww) " m wide; "
                                 (ms-sw-num (atof (rtos (- *sw-rw* w) 2 1))) " m left past the works, "
                                 "signals " (ms-sw-num (atof (rtos np 2 1))) " m apart")
                         (strcat "Timings (ARTSM 19, before adjustments): all red " (itoa (ms-tm-allred ar)) " s"
                                 (if (= lay "Multi") "" (strcat ", max green " (itoa (ms-tm-maxg ar)) " s"))
                                 ", min green 7 to 12 s"
                                 (if ped (strcat "; " (ms-tm-pedtxt *sw-rw*) "; vehicle to pedestrian all red at least "
                                                 (itoa (ms-tm-allred ar)) " s") ""))))
         (if (= lay "Side")
           (setq warn (cons "ARTSM 11.4: avoid 2-way signals where the shuttle section includes a junction; those waiting in the side road must see the front vehicle at both signals (11.5)." warn)))
         (if (and (= lay "Multi") (not pw)) (setq warn (cons "The side road's signal was not placed." warn)))
         (if note
           (progn
             (setq pt (getpoint "\nPick where the note goes <none>: "))
             (if pt
               (progn
                 (setq th (ms-label-setup))
                 (T_TM)
                 (command "_.mtext" pt "_H" th "_J" "_TL" "_W" (* 70 th) (ms-tab-join txt "\\P") "")))))
         (princ (strcat "\n" lname ": " (itoa (length (append taper rest))) " cones, " (itoa (length lit))
                        " lamps, " (itoa *sw-signs*) " signs, " (if two "4" "2") " signals"
                        (if ped ", 2 pedestrian signals." ".")))
         (foreach t1 txt (princ (strcat "\n  " t1)))
         (foreach w1 (reverse warn) (princ (strcat "\nCHECK: " w1)))))))
  (oldback))

;; page 17's distances behind the near kerb: the all red clearance distance from
;; WAIT HERE (wn) to WAIT HERE (wf), and the datum distances to the datum point at
;; dc along the works, od out in the open lane. Returns the three distances.
(defun ms-sh-dims (wn wf dc od / th o1 o2 dim rd r)
  (setq th (* 0.6 (ms-label-setup)) o1 (- -5.0 (* 2.0 (/ th *sw-sc*))) o2 (- o1 (* 3.0 (/ th *sw-sc*))))
  ;; an angle along the road that reads left to right or bottom to top
  (defun rd (r)
    (setq r (rem (+ r (* 4 pi)) (* 2 pi)))
    (if (and (> r (+ (/ pi 2) 1e-6)) (<= r (+ (* 1.5 pi) 1e-6))) (- r pi) r))
  (T_TM)
  (setvar "cecolor" "250")
  (defun dim (c1 c2 o txt / n i pts a m r)
    (setq n (max 2 (fix (+ (/ (abs (- c2 c1)) 2.0) 1.999))) i 0)
    (while (< i n) (setq pts (cons (ms-sw-p (+ c1 (* (- c2 c1) (/ i (float (1- n))))) o) pts) i (1+ i)))
    (ms-pline (reverse pts) 0.0 nil)
    (foreach c (list c1 c2)
      (ms-pline (list (ms-sw-p c (+ o 0.6)) (ms-sw-p c (- o 0.6))) 0.0 nil)
      (ms-pline (list (ms-sw-p (- c 0.4) (- o 0.4)) (ms-sw-p (+ c 0.4) (+ o 0.4))) (* 0.05 *sw-sc*) nil))
    (setq m (/ (+ c1 c2) 2.0) a (ms-sw-in m) r (rd (- a (/ pi 2))))
    ;; above the line as it reads: away from the road if the text's up points that way
    (command "_.text" "_J" (if (> (cos (- (+ r (/ pi 2)) (+ a pi))) 0) "_BC" "_TC")
             (polar (ms-sw-p m o) (+ a pi) (* 0.4 th)) th (ms-deg r) txt))
  (dim wn wf o2 (strcat "All red clearance distance " (ms-sw-num (atof (rtos (- wf wn) 2 1))) " m"))
  (dim wn dc o1 (strcat "Datum distance 1  " (ms-sw-num (atof (rtos (- dc wn) 2 1))) " m"))
  (dim dc wf o1 (strcat "Datum distance 2  " (ms-sw-num (atof (rtos (- wf dc) 2 1))) " m"))
  ;; the datum point, and a dashed line from it to the distances
  (command "_.donut" 0 (* 0.6 *sw-sc*) (ms-sw-p dc od) "")
  (setq o2 od)
  (while (> o2 o1)
    (ms-pline (list (ms-sw-p dc o2) (ms-sw-p dc (max o1 (- o2 0.6)))) 0.0 nil)
    (setq o2 (- o2 1.0)))
  (setq r (rd (- (ms-sw-in dc) (/ pi 2))))
  (command "_.text" "_J" "_ML" (polar (ms-sw-p dc od) r (* 0.8 th)) th (ms-deg r) "Datum Point")
  (setvar "cecolor" "BYLAYER")
  (list (- wf wn) (- dc wn) (- wf dc)))

;;; 2-way shuttle works (ARTSM section 10, page 17): the same as MSShuttleWorks
;;; without the crossing, one signal for each approach (or two), the clearance distances
(defun c:MSShuttle ()
  (setq *ms-sh-plain* T)
  (c:MSShuttleWorks)
  (setq *ms-sh-plain* nil)
  (princ))

;;; --------------------------------------------------------------------------
;;;  Stand-alone pedestrian crossing (ARTSM Guidance on the Use of Portable
;;;  Signals, section 13, page 29): a signalled crossing W wide across the road
;;;  at a point on a kerb, two vehicle signals for each approach at least 2.5 m
;;;  before it, a pedestrian signal and push button at each end, the pedestrian
;;;  WAIT HERE sign (7011.2) 3 m to 10 m before it and Signals Ahead (543).
;;;  Marked: the stop lines and studs that 13.8 allows. Options in *MS-SW-OPTS*.
;;; --------------------------------------------------------------------------
;; 13.8: zig-zags of 8 marks on each side of the crossing, from the stop lines
;; outwards, along both kerbs and the centre line
(defun ms-pc-zigzags (cx1 cx2 wt / o pts c sa sb k side)
  (foreach o (list 0.0 (/ *sw-rw* 2.0) *sw-rw*)
    (setq pts nil c (- cx1 wt 40.0))
    (while (<= c (+ cx2 wt 40.0)) (setq pts (cons (ms-2d (ms-sw-p c o)) pts) c (+ c 1.0)))
    (ms-kz-set (reverse pts))
    (foreach run (list (list (- cx1 wt) (- cx1 wt 30.0)) (list (+ cx2 wt) (+ cx2 wt 30.0)))
      (setq sa (ms-kz-station (ms-sw-p (car run) o)) sb (ms-kz-station (ms-sw-p (cadr run) o)))
      (setq k (ms-kz-at sa))
      (if (< sb sa) (setq k (list (car k) (+ (cadr k) pi))))
      (setq side (if (or (= o (/ *sw-rw* 2.0))
                         (>= (ms-cr-off (car k) (cadr k) (ms-sw-p (car run) (if (= o 0.0) 1.0 (- *sw-rw* 1.0)))) 0))
                   1.0 -1.0))
      (ms-kz-draw sa sb side "No" 8 (= o (/ *sw-rw* 2.0))))))

(defun c:MSPedCrossing (/ zz lay road row speed cw sg wt d adv sz note es kerb z drawn pc pf u pr q tg cx1 cx2
                          bd warn txt th pt mk sc)
  (oldstuff) (ms-kerb-snaps)
  (setq *ms-sw-o* *MS-SW-OPTS* *MS-SW-OPTS* nil *sw-sc* (ms-scale) *sw-count* 0 *sw-signs* 0
        *sw-pct* (ms-sw-n "signpct" 0.0))
  (setq lay (ms-sw-o "layout" nil))
  (if (not (member lay '("Plain" "Marked")))
    (progn (initget "Plain Marked")
           (setq lay (getkword "\nCrossing [Plain/Marked with stop lines and studs] <Plain>: "))
           (if (null lay) (setq lay "Plain"))))
  (setq mk (= lay "Marked") zz (and mk (= (ms-sw-o "zigzag" "No") "Yes")) road (ms-sw-o "road" "S30"))
  (if (not (member road '("S30" "S40" "S50"))) (setq road "S30"))
  (setq row (assoc road *ms-sw-roads*)
        speed (ms-sw-n "speed" (float (car (nth 12 row))))
        cw (ms-sw-n "W" 3.5) sg (ms-sw-n "sig" 2.5) wt (ms-sw-n "wait" 4.0)
        d (ms-sw-n "D" 45.0) adv (/= (ms-sw-o "advance" "Yes") "No")
        sz (fix (ms-sw-n "size" (float (nth 11 row)))) note (/= (ms-sw-o "note" "Yes") "No"))
  ;; the kerb: selected, or drawn now
  (setq z T)
  (while z
    (setq es (entsel "\nSelect the kerb at the crossing or <Enter> to draw it: "))
    (cond ((null es) (setq z nil))
          ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE")) (setq kerb (car es) z nil))
          (T (princ "\nThe kerb must be a polyline or a line."))))
  (if (not kerb)
    (progn
      (setq z nil kerb (entlast))
      (vl-cmdf "_.pline")
      (while (not (zerop (getvar "cmdactive")))
        (princ "\nDraw the kerb [Arc/Halfwidth/Length/Undo]: ")
        (vl-cmdf pause)
        (if (not z) (progn (setq z T) (vl-cmdf "w" 0 0))))
      (if (eq kerb (entlast)) (setq kerb nil) (setq kerb (entlast) drawn T))))
  (if kerb
    (progn
      (setq *sw-segs* (ms-al-segs kerb) *sw-tot* (ms-al-chain *sw-segs* (float (length *sw-segs*))))
      (setq pc (getpoint "\nPick the middle of the crossing on the kerb: "))))
  (if pc (setq pf (getpoint pc "\nPick a point on the opposite kerb (the far side of the carriageway): ")))
  (if pf
    (progn
      (setq u (car (ms-lt-param *sw-segs* (ms-2d pc)))
            pr (ms-lt-param *sw-segs* (ms-2d pf))
            q (ms-lt-at *sw-segs* (car pr)) tg (ms-lt-dirat *sw-segs* (car pr))
            *sw-side* (if (> (- (* (cos tg) (- (cadr pf) (cadr q))) (* (sin tg) (- (car pf) (car q)))) 0) 1.0 -1.0)
            *sw-dir* (- *sw-side*)
            *sw-c0* (ms-al-chain *sw-segs* u)
            *sw-rw* (/ (cadr pr) *sw-sc*)
            cx1 (/ cw -2.0) cx2 (/ cw 2.0) bd (min 0.8 (/ cw 3.0)))
      (cond
        ((< *sw-rw* 2.0) (princ "\nPick a point on the opposite kerb, across the carriageway."))
        (T
         (setvar "osmode" 0)
         (T_TM)
         ;; the crossing (clear, notionally designated)
         (ms-sw-fill cx1 cx2 0.0 *sw-rw* "RGB:178,210,185")
         ;; 13.8: the stop lines (at the WAIT HERE signs, across each approach) and studs
         (if mk
           (progn
             (T_Lines)
             (setvar "celtype" "Continuous")
             (ms-pline (list (ms-sw-p (- cx1 wt) 0.0) (ms-sw-p (- cx1 wt) (/ *sw-rw* 2.0))) (* 0.3 *sw-sc*) nil)
             (ms-pline (list (ms-sw-p (+ cx2 wt) (/ *sw-rw* 2.0)) (ms-sw-p (+ cx2 wt) *sw-rw*)) (* 0.3 *sw-sc*) nil)
             (T_Ltype "studs")
             (setq sc (ReturnScale))
             (setvar "celtype" "studs")
             (ms-studs (ms-sw-p cx1 0.0) (ms-sw-p cx1 *sw-rw*) sc)
             (ms-studs (ms-sw-p cx2 0.0) (ms-sw-p cx2 *sw-rw*) sc)
             (setvar "celtype" "BYLAYER")
             (if zz (ms-pc-zigzags cx1 cx2 wt))
             (T_TM)))
         ;; two vehicle signals for each approach, facing each other across the road
         (ms-sh-signal (- cx1 sg) -0.5 nil nil)
         (ms-sh-signal (- cx1 sg) (+ *sw-rw* 0.5) nil T)
         (ms-sh-signal (+ cx2 sg) (+ *sw-rw* 0.5) T nil)
         (ms-sh-signal (+ cx2 sg) -0.5 T T)
         ;; the pedestrian signals and push buttons at the ends of the crossing
         (ms-sh-ped (+ cx1 (min 0.5 (/ cw 4.0))) nil bd)
         (ms-sh-ped (- cx2 (min 0.5 (/ cw 4.0))) T (- bd))
         ;; the pedestrian WAIT HERE signs and Signals Ahead
         (ms-sw-sign "T_Temp" "Pedestrian Crossing Wait Here" nil (- cx1 wt) nil)
         (ms-sw-sign "T_Temp" "Pedestrian Crossing Wait Here" nil (+ cx2 wt) T)
         (if adv
           (progn (ms-sw-sign "T_Furniture" "Signals Ahead" nil (- cx1 wt d) nil)
                  (ms-sw-sign "T_Furniture" "Signals Ahead" nil (+ cx2 wt d) T)))
         ;; what the guidance asks
         (if (> speed 30)
           (setq warn (cons "Portable pedestrian facilities should only be used at 30 mph (ARTSM 13.3): consider a TTRO." warn)))
         (if (or (< cw 2.4) (> cw 10.0))
           (setq warn (cons "The crossing should be 2.4 m to 10 m wide, typically 3 to 4 m (ARTSM 13.6)." warn)))
         (if (< sg 2.5) (setq warn (cons "The signals should be at least 2.5 m before the crossing (page 29)." warn)))
         (if (or (< wt 3.0) (> wt 10.0))
           (setq warn (cons "The WAIT HERE signs should be 3 m to 10 m before the crossing (page 29)." warn)))
         (if (<= wt sg) (setq warn (cons "The WAIT HERE signs should be before the signals." warn)))
         (if (and drawn adv (or (< (+ *sw-c0* (* *sw-dir* (- cx1 wt d) *sw-sc*)) 0)
                                (> (+ *sw-c0* (* *sw-dir* (+ cx2 wt d) *sw-sc*)) *sw-tot*)))
           (setq warn (cons "The signs run past the ends of the kerb: they follow its end directions." warn)))
         (setq txt (list "STAND-ALONE PEDESTRIAN CROSSING (ARTSM Guidance on the Use of Portable Signals, section 13)"
                         (strcat "Timings (ARTSM 19): " (ms-tm-pedtxt *sw-rw*) "; vehicle to pedestrian all red 3 s (6 s at most)")
                         (strcat (cadr row) ", " (itoa (fix speed)) " mph; W " (ms-sw-num cw) " m, P "
                                 (ms-sw-num (atof (rtos *sw-rw* 2 1))) " m (kerb to kerb: sets the pedestrian timings)")
                         (strcat "Signals " (ms-sw-num sg) " m and WAIT HERE " (ms-sw-num wt) " m before the crossing"
                                 (if adv (strcat ", Signals Ahead " (ms-sw-num d) " m before WAIT HERE") "")
                                 ", signs " (itoa sz) " mm minimum"
                                 (if (> *sw-pct* 0) (strcat " (drawn at " (ms-sw-num *sw-pct*) "%)") ""))
                         (if mk (strcat "Stop lines at the WAIT HERE signs and studs either side of the crossing"
                                        (if zz ", zig-zags of 8 marks on each side" "") " (13.8)")
                                "No road markings (13.8: stop lines, studs and zig-zags are optional)")))
         (if note
           (progn
             (setq pt (getpoint "\nPick where the note goes <none>: "))
             (if pt
               (progn
                 (setq th (ms-label-setup))
                 (T_TM)
                 (command "_.mtext" pt "_H" th "_J" "_TL" "_W" (* 70 th) (ms-tab-join txt "\\P") "")))))
         (princ (strcat "\nStand-alone pedestrian crossing: " (itoa *sw-signs*)
                        " signs, 4 signals, 2 pedestrian signals."))
         (foreach t1 txt (princ (strcat "\n  " t1)))
         (foreach w1 (reverse warn) (princ (strcat "\nCHECK: " w1)))))))
  (oldback))

;;; --------------------------------------------------------------------------
;;;  Signal timings from the ARTSM Guidance on the Use of Portable Signals,
;;;  section 19, before any adjustment for line of sight, gradient, 20 mph
;;;  roads or turning (the Signal Timings button has those)
;;; --------------------------------------------------------------------------
;; vehicle to vehicle all-red seconds for a WAIT HERE to WAIT HERE (or datum)
;; distance of d metres: column 1 of 19.1, pro rata from 150 m to 300 m
(defun ms-ceil (x) (if (> x (fix x)) (1+ (fix x)) (fix x)))
(defun ms-tm-allred (d)
  (cond ((< d 150.0) (1+ (fix (/ d 10.0))))
        ((< d 200.0) (ms-ceil (+ 16.0 (* (- d 150.0) 0.08))))
        ((< d 250.0) (ms-ceil (+ 21.0 (* (- d 200.0) 0.08))))
        (T (ms-ceil (+ 26.0 (* (- d 250.0) 0.08))))))
;; 19.5: the max green for a 2-way shuttle by the WAIT HERE to WAIT HERE distance
(defun ms-tm-maxg (d)
  (cond ((< d 30.0) 30) ((<= d 75.0) 35) ((<= d 135.0) 40) ((<= d 195.0) 45) (T 50)))
;; 19.3: (invitation blackout clearance) seconds for a crossing P metres kerb to
;; kerb, TSM chapter 6 at 1.2 m/s; nil past 21.6 m (ask the authority)
(defun ms-tm-ped (pp / i)
  (setq i (if (<= pp 7.2) 0 (fix (+ (/ (- pp 7.2) 1.2) 0.999999))))
  (if (<= i 12)
    (list (nth i '(6 6 6 6 6 7 7 8 8 9 9 10 10)) (+ 3 i) 3)))
(defun ms-tm-pedtxt (pp / k)
  (setq k (ms-tm-ped pp))
  (if k
    (strcat "pedestrian invitation " (itoa (car k)) " s, blackout " (itoa (cadr k)) " s, clearance "
            (itoa (caddr k)) " s (TSM at 1.2 m/s, P rounded up)")
    "P over 21.6 m: ask the highway authority for the pedestrian timings"))
;; the manual Stop/Go boards' two-way flow limit for a coned area np long (page 60)
(defun ms-sg-flow (np)
  (cond ((<= np 100) 1400) ((<= np 200) 1250) ((<= np 300) 1050) ((<= np 400) 950) (T 850)))

;; the Signal Timings button's table, placed at a point picked
(defun c:MSTimingsText (/ pt th txt)
  (oldstuff)
  (setq txt *MS-TM-TEXT* *MS-TM-TEXT* nil)
  (if (and txt (setq pt (getpoint "\nPick where the timings go: ")))
    (progn
      (setq th (ms-label-setup))
      (T_TM)
      (command "_.mtext" pt "_H" th "_J" "_TL" "_W" (* 80 th) (ms-tab-join txt "\\P") "")))
  (oldback)
  (princ))
(defun c:MSTimings ()
  (princ "\nUse the Signal Timings button on the Street Works tab: it works the timings out from the distances.")
  (princ))

;; a sign on its post at a point, for traffic going the way up: the sign on the
;; traffic's left of the post (a post at the left kerb, the sign behind it)
(defun ms-sign-pt (cat base st post up / away fp f gap sp)
  (setq away (+ up (/ pi 2))
        fp (ms-sw-sf "T_TM" "Sign Symbolic") f (ms-sw-sf cat base)
        gap (+ (* 0.78 fp) (* 0.3 *sw-sc*))
        sp (polar (polar post away (+ gap (* 1.2 f))) up (- f)))
  (ms-sw-ins "T_TM" "Sign Symbolic" nil post fp away)
  (ms-sw-ins cat base st sp f (- up (/ pi 2)))
  (setq *sw-signs* (1+ *sw-signs*))
  sp)
;; a straight distance line from p1 to p2 with ticks, its text above it
(defun ms-sh-sdim (p1 p2 txt th / a r)
  (setvar "cecolor" "250")
  (ms-pline (list p1 p2) 0.0 nil)
  (setq a (angle p1 p2))
  (foreach q (list p1 p2)
    (ms-pline (list (polar q (+ a (/ pi 2)) (* 0.6 *sw-sc*)) (polar q (- a (/ pi 2)) (* 0.6 *sw-sc*))) 0.0 nil)
    (ms-pline (list (polar (polar q a (* -0.4 *sw-sc*)) (- a (/ pi 2)) (* 0.4 *sw-sc*))
                    (polar (polar q a (* 0.4 *sw-sc*)) (+ a (/ pi 2)) (* 0.4 *sw-sc*))) (* 0.05 *sw-sc*) nil))
  (setq r (rem (+ a (* 4 pi)) (* 2 pi)))
  (if (and (> r (+ (/ pi 2) 1e-6)) (<= r (+ (* 1.5 pi) 1e-6))) (setq r (- r pi)))
  (command "_.text" "_J" "_BC" (polar (mapcar '(lambda (x y) (/ (+ x y) 2.0)) p1 p2) (+ r (/ pi 2)) (* 0.4 th))
           th (ms-deg r) txt)
  (setvar "cecolor" "BYLAYER"))

;; traffic barriers end to end along the kerb from c1 to c2, o out from it
(defun ms-sw-barrier-along (c1 c2 o / f n i c)
  (setq f (ms-sw-f "T_TM" "Traffic Barrier") n (max 1 (fix (+ (/ (abs (- c2 c1)) (/ (* 2.52 f) *sw-sc*)) 0.999))) i 0)
  (while (< i n)
    (setq c (+ c1 (* (+ i 0.5) (/ (- c2 c1) n))))
    (ms-sw-ins "T_TM" "Traffic Barrier" nil (ms-sw-p c o) f (cadr (ms-sw-base c)))
    (setq i (1+ i))))

;;; --------------------------------------------------------------------------
;;;  Footway works (Safety at Street Works and Road Works): works entirely on
;;;  the footway (page 33), or pedestrians diverted into a walkway in the
;;;  carriageway (page 34). Options in *MS-SW-OPTS*.
;;; --------------------------------------------------------------------------
(defun c:MSFootwayWorks (/ lay road row speed ww wk s w col tl ncones nlights d e lc sz lamps note es kerb z drawn
                           p1 p2 pb pf u1 u2 c1 c2 pr q tg sb lw fw o1 a te ts xe r1 r2 taper rest lit f warn txt
                           th pt lname left k i)
  (oldstuff) (ms-kerb-snaps)
  (setq *ms-sw-o* *MS-SW-OPTS* *MS-SW-OPTS* nil *sw-sc* (ms-scale) *sw-count* 0 *sw-signs* 0
        *sw-pct* (ms-sw-n "signpct" 0.0))
  (setq lay (ms-sw-o "layout" nil))
  (if (not (member lay '("Footway" "Walkway")))
    (progn (initget "Footway Walkway")
           (setq lay (getkword "\nWorks [Footway (entirely on the footway)/Walkway (pedestrians in the carriageway)] <Footway>: "))
           (if (null lay) (setq lay "Footway"))))
  (setq road (ms-sw-o "road" "S30"))
  (if (not (member road '("S30" "S40" "S50"))) (setq road "S30"))
  (setq row (assoc road *ms-sw-roads*)
        speed (ms-sw-n "speed" (float (car (nth 12 row))))
        ww (ms-sw-n "works" (if (= lay "Footway") 1.0 1.2)))
  (setq s (ms-sw-n "S" (float (nth 8 row))) wk ww w (+ wk s)
        col (fix (ms-sw-n "col" (float (min 7 (max 1 (fix (+ w 0.999)))))))
        tl (ms-sw-n "T" (float (nth (1- col) (nth 5 row))))
        ncones (fix (ms-sw-n "N" (float (nth (1- col) (nth 6 row)))))
        nlights (fix (ms-sw-n "lights" (float (nth (1- col) (nth 7 row)))))
        d (ms-sw-n "D" (float (nth 4 row))) e (ms-sw-n "E" (float (nth 10 row)))
        lc (ms-sw-n "L" (ms-sw-lclear speed))
        sz (fix (ms-sw-n "size" (float (nth 11 row))))
        lamps (ms-sw-o "lamps" "Table") note (/= (ms-sw-o "note" "Yes") "No")
        lname (if (= lay "Footway") "Works entirely on the footway" "Works on the footway with a pedestrian walkway in the carriageway"))
  ;; the kerb: selected, or drawn now
  (setq z T)
  (while z
    (setq es (entsel "\nSelect the kerb beside the works or <Enter> to draw it: "))
    (cond ((null es) (setq z nil))
          ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE")) (setq kerb (car es) z nil))
          (T (princ "\nThe kerb must be a polyline or a line."))))
  (if (not kerb)
    (progn
      (setq z nil kerb (entlast))
      (vl-cmdf "_.pline")
      (while (not (zerop (getvar "cmdactive")))
        (princ "\nDraw the kerb [Arc/Halfwidth/Length/Undo]: ")
        (vl-cmdf pause)
        (if (not z) (progn (setq z T) (vl-cmdf "w" 0 0))))
      (if (eq kerb (entlast)) (setq kerb nil) (setq kerb (entlast) drawn T))))
  (if kerb
    (progn
      (setq *sw-segs* (ms-al-segs kerb) *sw-tot* (ms-al-chain *sw-segs* (float (length *sw-segs*))))
      (setq p1 (getpoint "\nPick one end of the works along the kerb: "))))
  (if p1 (setq p2 (getpoint p1 "\nPick the other end of the works: ")))
  (if p2 (setq pb (getpoint p2 "\nPick a point on the back of the footway: ")))
  (if (and pb (= lay "Walkway"))
    (setq pf (getpoint pb "\nPick a point on the opposite kerb (the far side of the carriageway): ")))
  (if (and pb (or pf (= lay "Footway")))
    (progn
      (setq u1 (car (ms-lt-param *sw-segs* (ms-2d p1))) u2 (car (ms-lt-param *sw-segs* (ms-2d p2)))
            c1 (ms-al-chain *sw-segs* u1) c2 (ms-al-chain *sw-segs* u2)
            pr (ms-lt-param *sw-segs* (ms-2d pb))
            q (ms-lt-at *sw-segs* (car pr)) tg (ms-lt-dirat *sw-segs* (car pr))
            sb (if (> (- (* (cos tg) (- (cadr pb) (cadr q))) (* (sin tg) (- (car pb) (car q)))) 0) 1.0 -1.0)
            *sw-side* (- sb) *sw-dir* (- *sw-side*)
            *sw-c0* (if (> *sw-dir* 0) (min c1 c2) (max c1 c2))
            fw (/ (cadr pr) *sw-sc*) lw (/ (abs (- c2 c1)) *sw-sc*) *sw-rw* 0.0)
      (if pf (setq *sw-rw* (/ (cadr (ms-lt-param *sw-segs* (ms-2d pf))) *sw-sc*)))
      (cond
        ((< lw 0.5) (princ "\nPick the two ends of the works further apart."))
        ((and (= lay "Footway") (>= ww fw))
         (princ (strcat "\nThe works (" (ms-sw-num ww) " m) are as wide as the footway (" (ms-sw-num (atof (rtos fw 2 1)))
                        " m): make the works narrower, pick the back of the footway again, or use the walkway layout.")))
        ((and (= lay "Walkway") (<= *sw-rw* w))
         (princ "\nThe carriageway is no wider than the walkway and the safety zone: pick the opposite kerb."))
        (T
         (setvar "osmode" 0)
         (T_TM)
         (setq a 0.0)
         (if (= lay "Footway")
           (progn
             ;; the works at the back of the footway, behind a continuous barrier
             (setq o1 (- ww fw) left (- fw ww))
             (ms-sw-fill a lw (- fw) o1 "RGB:150,200,150")
             (setvar "cecolor" "1")
             (ms-sw-area a lw (- fw) o1 0.12)
             (setvar "cecolor" "BYLAYER")
             (ms-sw-barrier-along a lw (+ o1 0.15))
             (ms-sw-barrier (- a 0.15) (- fw) (+ o1 0.15))
             (ms-sw-barrier (+ lw 0.15) (- fw) (+ o1 0.15))
             (if (< left 1.0)
               (setq warn (cons (strcat "Only " (ms-sw-num (atof (rtos left 2 2)))
                                        " m of footway is left: 1.0 m is the absolute minimum (page 28).") warn))
               (if (< left 1.5)
                 (setq warn (cons (strcat (ms-sw-num (atof (rtos left 2 2)))
                                          " m of footway is left: 1.5 m is the preferred minimum (page 28).") warn))))
             (setq txt (list (strcat (strcase lname) " (Safety at Street Works and Road Works, 2013, page 33)")
                             (strcat "Works " (ms-sw-num (atof (rtos lw 2 1))) " m long, " (ms-sw-num ww)
                                     " m wide from the back of the footway; footway " (ms-sw-num (atof (rtos fw 2 1)))
                                     " m, " (ms-sw-num (atof (rtos left 2 2))) " m left (1.5 m preferred, 1.0 m minimum)")
                             "Advance signs are not needed when the works, signing, lighting and guarding are all on the footway."
                             "An information board must be displayed.")))
           (progn
             ;; the works across the footway, the walkway in the carriageway with a
             ;; wheelchair ramp at each end, and the coned area outside it
             (setq r1 (- a 1.2) r2 (+ lw 1.2) te (- r1 lc) ts (- te tl) xe (+ r2 w)
                   taper (ms-sw-line ts 0.0 te w ncones)
                   rest (append (cdr (ms-sw-line te w r2 w (ms-sw-nsp te w r2 w 9.0)))
                                (cdr (ms-sw-line r2 w xe 0.0 (ms-sw-nsp r2 w xe 0.0 1.2)))))
             (ms-sw-fill a lw (- fw) 0.0 "RGB:150,200,150")
             (setvar "cecolor" "1")
             (ms-sw-area a lw (- fw) 0.0 0.12)
             (setvar "cecolor" "BYLAYER")
             (ms-sw-fill (- r1 0.2) (+ r2 0.2) 0.0 wk "RGB:236,236,236")
             (ms-sw-fill (- r1 0.2) (+ r1 0.8) -0.5 0.4 "RGB:255,220,0")
             (ms-sw-fill (- r2 0.8) (+ r2 0.2) -0.5 0.4 "RGB:255,220,0")
             ;; continuous barriers: the traffic side of the walkway, between it and
             ;; the works, and across the footway at each end of the works
             (ms-sw-barrier-along (- r1 0.2) (+ r2 0.2) (+ wk 0.1))
             (ms-sw-barrier-along a lw 0.1)
             (ms-sw-barrier (- a 0.15) (- fw) 0.0)
             (ms-sw-barrier (+ lw 0.15) (- fw) 0.0)
             (ms-dw-cones (append taper rest))
             (setq lit nil)
             (cond ((= lamps "All") (setq lit (append taper rest)))
                   ((= lamps "Table")
                    (if (> nlights 0) (setq lit (ms-dw-lit taper nlights)))
                    (if (>= speed 40) (setq lit (append lit rest)))))
             (if lit
               (progn
                 (setvar "cecolor" "30")
                 (foreach p lit (command "_.donut" (* 0.55 *sw-sc*) (* 0.75 *sw-sc*) (ms-sw-p (car p) (cadr p)) ""))
                 (setvar "cecolor" "BYLAYER")))
             (setq f (ms-sw-sf "T_TM" "Directional Arrow"))
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p ts 0.0) f (ms-sw-in ts))
             (ms-sw-ins "T_TM" "Directional Arrow" "Keep Right" (ms-sw-p te (max 0.0 (- w 0.8))) f (ms-sw-in te))
             ;; Footway Closed at each end, facing the people on the footway
             ;; (at 40%, about 0.9 m by 1.2 m, just before the barriers across the footway)
             (setq k (* 0.4 (ms-sw-sf "T_TM" "Temporary Footway Closure")))
             (ms-sw-ins "T_TM" "Temporary Footway Closure" "Temp Footway Closure" (ms-sw-p (- a 1.15) (/ fw -2.0)) k
                        (- (cadr (ms-sw-base (- a 1.15))) (/ pi 2)))
             (ms-sw-ins "T_TM" "Temporary Footway Closure" "Temp Footway Closure" (ms-sw-p (+ lw 1.15) (/ fw -2.0)) k
                        (+ (cadr (ms-sw-base (+ lw 1.15))) (/ pi 2)))
             ;; signs as the basic layout
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (- ts d) nil)
             (ms-sw-sign "T_TM" "Road Narrows Ahead" "Left" (- ts (/ d 2.0)) nil)
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (+ xe e) nil)
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works" (+ xe d) T)
             (ms-sw-sign "T_TM" "Road Narrows Ahead" "Right" (+ xe (/ d 2.0)) T)
             (ms-sw-sign "T_TM" "Road Works Ahead" "Road Works + End" (- ts e) T)
             (if (< wk 1.0)
               (setq warn (cons "The walkway should be 1.2 m wide, 1.0 m at the very least (page 29)." warn))
               (if (< wk 1.2) (setq warn (cons "The walkway should be 1.2 m wide where it can be (page 29)." warn))))
             (if (< (- *sw-rw* w) 3.0)
               (setq warn (cons (strcat "Only " (ms-sw-num (atof (rtos (- *sw-rw* w) 2 1)))
                                        " m of carriageway is left past the works: check page 52, it may need shuttle working.") warn)))
             (if (and drawn (or (< (+ *sw-c0* (* *sw-dir* (- ts d) *sw-sc*)) 0) (> (+ *sw-c0* (* *sw-dir* (+ xe d) *sw-sc*)) *sw-tot*)))
               (setq warn (cons "The signs run past the ends of the kerb: they follow its end directions." warn)))
             (setq txt (list (strcat (strcase lname) " (Safety at Street Works and Road Works, 2013, page 34)")
                             (strcat (cadr row) ", " (itoa (fix speed)) " mph; walkway " (ms-sw-num wk)
                                     " m with wheelchair ramps at each end, S " (ms-sw-num s) " m")
                             (strcat "D " (ms-sw-num d) " m, T " (ms-sw-num tl) " m with " (itoa ncones) " cones, L "
                                     (ms-sw-num lc) " m, E " (ms-sw-num e) " m, signs " (itoa sz) " mm minimum"
                                     (if (> *sw-pct* 0) (strcat " (drawn at " (ms-sw-num *sw-pct*) "%)") ""))
                             (strcat "Works " (ms-sw-num (atof (rtos lw 2 1))) " m long across the "
                                     (ms-sw-num (atof (rtos fw 2 1))) " m footway; "
                                     (ms-sw-num (atof (rtos (- *sw-rw* w) 2 1))) " m of carriageway left past the works")
                             "An information board must be displayed."))))
         (if note
           (progn
             (setq pt (getpoint "\nPick where the note goes <none>: "))
             (if pt
               (progn
                 (setq th (ms-label-setup))
                 (T_TM)
                 (command "_.mtext" pt "_H" th "_J" "_TL" "_W" (* 70 th) (ms-tab-join txt "\\P") "")))))
         (princ (strcat "\n" lname ": " (itoa *sw-signs*) " signs" (if taper (strcat ", " (itoa (length (append taper rest))) " cones") "") "."))
         (foreach t1 txt (princ (strcat "\n  " t1)))
         (foreach w1 (reverse warn) (princ (strcat "\nCHECK: " w1)))))))
  (oldback))

(defun T_TempSigns () (ms-layer (ReturnTempSignsLayer) 1))
(defun ms-temp-sign (base) (oldstuff) (T_TempSigns) (ms-insert "T_Temp" base nil nil) (oldback))
;; New Signals Ahead: on the Temporary Signs tab and layer; the block is kept with the furniture
(defun c:NewSigsAhead () (oldstuff) (T_TempSigns) (ms-insert "T_Furniture" "New Signals Ahead" nil nil) (oldback))
(defun c:TSToads () (ms-temp-sign "Migratory Toad Crossing"))              ; item 1, diagram 551.1
(defun c:TSFlood () (ms-temp-sign "Flood"))                                ; item 2, diagram 554A
(defun c:TSNoSmoking () (ms-temp-sign "No Smoking"))                       ; item 3, diagram 554D
(defun c:TSIceSnow () (ms-temp-sign "Ice or Snow"))                        ; item 4, diagram 554.2
(defun c:TSUnevenRoad () (ms-temp-sign "Uneven Road"))                     ; item 5, diagram 556
(defun c:TSSlipperyRoad () (ms-temp-sign "Slippery Road"))                 ; item 6, diagram 557
(defun c:TSOtherDanger () (ms-temp-sign "Other Danger"))                   ; item 7, diagram 562
(defun c:TSCycleRace () (ms-temp-sign "Cycle Race or Test"))               ; item 8, diagram 950
(defun c:TSRoadWorks () (ms-temp-sign "Road Works Temporary"))             ; item 9, diagram 7001
(defun c:TSChippings () (ms-temp-sign "Loose Chippings"))                  ; item 10, diagram 7009
(defun c:TSWaitHere () (ms-temp-sign "Wait Here"))                         ; Sch 14 Pt 2 item 58, diagram 7011
(defun c:TSJunctionWait () (ms-temp-sign "Junction Control Wait Here"))    ; Sch 14 Pt 2 item 59, diagram 7011.1
(defun c:TSPedWait () (ms-temp-sign "Pedestrian Crossing Wait Here"))      ; Sch 14 Pt 2 item 60, diagram 7011.2
(defun c:TSLightsOff () (ms-temp-sign "Traffic Lights Not In Use"))        ; Sch 14 Pt 2 item 61, diagram 7019
(defun c:TSSignalControl () (ms-temp-sign "Traffic Under Signal Control")) ; Sch 14 Pt 2 item 62, diagram 7021
(defun c:TSNotSignal () (ms-temp-sign "Joining Traffic Not Signal Controlled")) ; Sch 14 Pt 2 item 63, diagram 7022
(defun c:TSStop () (ms-temp-sign "Stop Board"))                            ; Sch 14 Pt 2 item 64, diagram 7023
(defun c:TSGo () (ms-temp-sign "Go Board"))                                ; Sch 14 Pt 2 item 65, diagram 7024
(defun c:TSStopWorks () (ms-temp-sign "Stop Works"))                       ; Sch 14 Pt 2 item 66, diagram 7031
(defun c:TSNewLevelCrossing () (ms-temp-sign "New Level Crossing Ahead"))  ; Sch 14 Pt 2 item 67, diagram 790

;;; ==========================================================================
;;;  Advisory Signs (TSRGD 2016 Schedule 11 Part 2 upright signs, items 1-29, 33-50, 55-57, 63-70 and 72-74).
;;;  Inserted at the bottom centre; the variant is picked as the type.
;;; ==========================================================================
(defun T_AdvisorySigns () (ms-layer (ReturnAdvisoryLayer) 5))
(defun ms-adv-sign (base) (oldstuff) (T_AdvisorySigns) (ms-insert "T_Advisory" base nil nil) (oldback))
(defun c:ASPriority () (ms-adv-sign "Priority Over Oncoming"))                ; item 1, diagram 811A/811B
(defun c:ASOneWay () (ms-adv-sign "One Way Pedestrians"))                     ; item 2, diagram 810
(defun c:ASRamp () (ms-adv-sign "Ramped Access"))                             ; item 3, diagram 814.2/814.4
(defun c:ASSteps () (ms-adv-sign "Stepped Access"))                           ; item 4, diagram 814.1/814.3
(defun c:ASNoThrough () (ms-adv-sign "No Through Road"))                      ; item 5, diagram 816
(defun c:ASNoThroughStreet () (ms-adv-sign "No Through Road Street Name"))    ; item 6, diagram 816.1
(defun c:ASNoThroughJunction () (ms-adv-sign "No Through Road Junction Ahead")) ; item 7, diagram 817
(defun c:ASSingleTrack () (ms-adv-sign "Single Track Road"))                  ; item 8, diagram 821
(defun c:ASPassingPlace () (ms-adv-sign "Passing Place"))                     ; item 9, diagram 822
(defun c:ASTunnelName () (ms-adv-sign "Tunnel Name"))                         ; item 10, diagram 892/893
(defun c:ASDualAhead () (ms-adv-sign "Dual Carriageway Ahead"))               ; item 11, diagram 818.1
(defun c:ASDualFor () (ms-adv-sign "Dual Carriageway For"))                   ; item 12, diagram 818.1A
(defun c:ASNoHardShoulder () (ms-adv-sign "No Hard Shoulder"))                ; item 13, diagram 820.1
(defun c:ASLaneGain () (ms-adv-sign "Lane Gain"))                             ; item 14, diagram 873/874
(defun c:ASLaneDrop () (ms-adv-sign "Lane Drop"))                             ; item 15, diagram 872.1
(defun c:ASOvertakeAhead () (ms-adv-sign "Overtaking Lane Ahead"))            ; item 16, diagram 887
(defun c:ASOvertakeFor () (ms-adv-sign "Overtaking Lane For"))                ; item 17, diagram 888
(defun c:ASOneLane () (ms-adv-sign "One Lane No Overtaking"))                 ; item 18, diagram 889
(defun c:ASOvertakeEnds () (ms-adv-sign "Overtaking Lane Ends"))              ; item 19, diagram 890
(defun c:ASOvertakeEndsDual () (ms-adv-sign "Overtaking Lane Ends Dual"))     ; item 20, diagram 891
(defun c:ASCountdown () (ms-adv-sign "Countdown Markers"))                    ; item 21, diagram 823/824/825
(defun c:ASLaneDestination () (ms-adv-sign "Lane Destination"))               ; item 22, diagram 877
(defun c:ASUnsuitable () (ms-adv-sign "Unsuitable For"))                      ; item 23, diagram 820
(defun c:ASUnsuitableHGV () (ms-adv-sign "Unsuitable For HGVs"))              ; item 24, diagram 820A
(defun c:ASSpeedCheck () (ms-adv-sign "Police Speed Check"))                  ; item 25, diagram 829.5
(defun c:ASPoliceWaiting () (ms-adv-sign "Police Waiting"))                   ; item 26, diagram 829.6
(defun c:ASHomeZone () (ms-adv-sign "Home Zone"))                             ; item 27, diagram 881
(defun c:ASHomeZoneEnd () (ms-adv-sign "Home Zone End"))                      ; item 28, diagram 882
(defun c:ASSharedSpace () (ms-adv-sign "Shared Space"))                       ; item 29, diagram 886
(defun c:ASBusesOnly () (ms-adv-sign "Buses Only"))                           ; item 33, diagram 953.3
(defun c:ASBusLaneJunction () (ms-adv-sign "Bus Lane At Junction"))           ; item 34, diagram 962
(defun c:ASCycleLaneJunction () (ms-adv-sign "Cycle Lane At Junction"))       ; item 35, diagram 962.1
(defun c:ASContraflow () (ms-adv-sign "Contraflow Bus And Cycle Lane"))       ; item 36, diagram 962.2
(defun c:ASWithFlowBus () (ms-adv-sign "With-flow Bus Lane Ahead"))           ; item 37, diagram 958
(defun c:ASWithFlowCycle () (ms-adv-sign "With-flow Cycle Lane Ahead"))       ; item 38, diagram 958.1
(defun c:ASCycleRouteNumber () (ms-adv-sign "Cycle Route Number"))            ; item 39, diagram 2602.2
(defun c:ASLookBus () (ms-adv-sign "Look Bus Lane"))                          ; item 40, diagram 963
(defun c:ASLookCycle () (ms-adv-sign "Look Cycle Lane"))                      ; item 41, diagram 963.1
(defun c:ASLookBusCycle () (ms-adv-sign "Look Bus And Cycle Lane"))           ; item 42, diagram 963.2
(defun c:ASLookTram () (ms-adv-sign "Look Tramway"))                          ; item 43, diagram 963.3
(defun c:ASCycleRoute () (ms-adv-sign "Cycle Route On Carriageway"))          ; item 44, diagram 967
(defun c:ASEndCycleRoute () (ms-adv-sign "End Of Cycle Route"))               ; item 45, diagram 965
(defun c:ASCyclistsDismount () (ms-adv-sign "Cyclists Dismount"))             ; item 46, diagram 966
(defun c:ASCycleParking () (ms-adv-sign "Cycle Parking"))                     ; item 47, diagram 968/968.1
(defun c:ASTaxiRank () (ms-adv-sign "Taxi Rank Information"))                 ; item 48, diagram 857.1
(defun c:ASKeepDistance () (ms-adv-sign "Keep Your Distance"))                ; item 49, diagram 2934
(defun c:ASKeepApart () (ms-adv-sign "Keep Apart 2 Chevrons"))                ; item 50, diagram 2933
(defun c:ASParkingAhead () (ms-adv-sign "Parking Ahead"))                     ; item 55, diagram 2501
(defun c:ASParking () (ms-adv-sign "Parking Place"))                          ; item 56, diagram 801
(defun c:ASSOSAhead () (ms-adv-sign "Emergency Telephone Ahead"))             ; item 57, diagram 2713.1
(defun c:ASSignalCameras () (ms-adv-sign "Traffic Signal Cameras"))           ; item 63, diagram 878
(defun c:ASCamera30 () (ms-adv-sign "Speed Camera 30"))                       ; item 64, diagram 880
(defun c:ASCameraNSL () (ms-adv-sign "Speed Camera National Limit"))          ; item 65, diagram 880.1
(defun c:ASHospital () (ms-adv-sign "Hospital Ahead"))                        ; item 66, diagram 827.1/827.2/827.3
(defun c:ASKeepCrossingClear () (ms-adv-sign "Keep Crossing Clear"))          ; item 67, diagram 775
(defun c:ASPhoneBeforeCrossing () (ms-adv-sign "Phone Before Crossing"))      ; item 68, diagram 783
(defun c:ASCrossingName () (ms-adv-sign "Level Crossing Name"))               ; item 69, diagram 785.1
(defun c:ASParkUsePhone () (ms-adv-sign "Park Here And Use Phone"))           ; item 70, diagram 786
(defun c:ASPhoneDirection () (ms-adv-sign "Telephone Direction"))             ; item 72, diagram 788
(defun c:ASPassEitherSide () (ms-adv-sign "Pass Either Side"))                ; item 73, diagram 611
(defun c:ASPremises () (ms-adv-sign "Premises Entry And Exit"))               ; item 74, diagram 833/834/835/836

;;; ==========================================================================
;;;  Standard details (the ribbon app shows the picker and sets *MS-STD-FILE*)
;;; ==========================================================================

(defun c:MSstandards (/ f pt sc)
  (oldstuff) (ms-abs-angles)
  (setq f *MS-STD-FILE* *MS-STD-FILE* nil)
  (if (not f)
    (progn
      (setq f (getstring T "\nStandard detail name (from StandardDetails, no .dwg): "))
      (if (/= f "") (setq f (ms-path (strcat "StandardDetails/" f ".dwg"))) (setq f nil))))
  (cond
    ((null f) nil)
    ((not (findfile f)) (princ (strcat "\nNot found: " f)))
    ((setq pt (getpoint "\nSelect Position: "))
     (ms-layer (ms-getd "StandardsLayer" "MS_Standards") (ms-colour "StandardsColour" 7))
     (setq sc (* (ms-scale) (/ (ms-num "StandardsSize" 50.0) 100.0)))
     (setvar "attreq" 0)
     (command "-insert" f pt sc sc 0)))
  (oldback)
)

;;; ==========================================================================
;;;  Key builder
;;; ==========================================================================

;; (heading-tag enable-tag layer-function items)
;; item: (category base trigger-states label scale-mult rot-offset-deg key-state
;;        layer-function attribute-values)
;;   trigger-states nil = any reference of the block
;;   items with the same label in a section share one line (left and right hand)
;;   after adding an item, run Tools/make_key_sizes.py
(setq *ms-key-sections*
 '(("KeyHeadingPoles" "HeadingEnablePoles" ReturnSignalLayer
    (("T_Signals" "Mpole" ("Standard Pole") "Standard Pole" 1.0 0 "Standard Pole")
     ("T_Signals" "Mpole" ("Crank Pole") "Crank Pole" 1.0 0 "Crank Pole")
     ("T_Signals" "Mpole" ("Stub Pole") "Stub Pole (2m)" 1.0 0 "Stub Pole")
     ("T_Signals" "Mpole" ("Wide Base") "Wide Base" 1.0 0 "Wide Base")
     ("T_Signals" "Mpole" ("Wide Base + Low Level Access") "Wide Base, Low Level Access" 1.0 0 "Wide Base + Low Level Access")
     ("T_Signals" "Mpole" ("Urban 64 Block") "Urban 64 Block and Pole" 1.0 0 "Urban 64 Block")
     ("T_Signals" "Mast Arm" ("Mast Arm 4m" "Mast Arm 6m" "Mast Arm 8m" "Mast Arm 10m" "Mast Arm 12m") "Mast Arm" 1.0 0 "Mast Arm 4m")
     ("T_Signals" "Mast Arm" ("Mast Arm 4m Rotating" "Mast Arm 6m Rotating" "Mast Arm 8m Rotating" "Mast Arm 10m Rotating" "Mast Arm 12m Rotating") "Rotating Mast Arm" 1.0 0 "Mast Arm 4m Rotating")))
   ("KeyHeadingPrimarySigs" "HeadingEnablePrimarySigs" ReturnSignalLayer
    (("T_Signals" "Mpri" ("P- F Green") "Full Green" 1.0 0 "P- F Green")
     ("T_Signals" "Mpri" ("P- RTA") "Right Turn Arrow" 1.0 0 "P- RTA")
     ("T_Signals" "Mpri" ("P- LTA") "Left Turn Arrow" 1.0 0 "P- LTA")
     ("T_Signals" "Mpri" ("P- Ahead (L)") "Ahead" 1.0 0 "P- Ahead (L)")
     ("T_Signals" "Mpri" ("P- Ahead (R)") "Ahead" 1.0 0 "P- Ahead (R)")
     ("T_Signals" "Mpri" ("P- RTIGA") "RTIGA" 1.0 0 "P- RTIGA")
     ("T_Signals" "Mpri" ("P- LT Filter") "Left Turn Filter" 1.0 0 "P- LT Filter")
     ("T_Signals" "Mpri" ("P- Cycle") "Cycle Signal" 1.0 0 "P- Cycle")
     ("T_Signals" "Mpri" ("P- Cycle Filter") "Green Cycle Aspect" 1.0 0 "P- Cycle Filter")
     ("T_Signals" "Mpri" ("P- Tram") "Tram Signal" 1.0 0 "P- Tram")
     ("T_Signals" "Mpri" ("P- Bus") "Bus Signal" 1.0 0 "P- Bus")
     ("T_Signals" "Mllcs" nil "Low Level Cycle Signal" 1.0 0 nil)
     ("T_Signals" "Mwigwag" nil "Wig Wag Signal" 1.0 0 nil)))
   ("KeyHeadingSecondarySigs" "HeadingEnableSecSigs" ReturnSignalLayer
    (("T_Signals" "Msec" ("S- F Green") "Full Green" 1.0 0 "S- F Green")
     ("T_Signals" "Msec" ("S- RTA") "Right Turn Arrow" 1.0 0 "S- RTA")
     ("T_Signals" "Msec" ("S- LTA") "Left Turn Arrow" 1.0 0 "S- LTA")
     ("T_Signals" "Msec" ("S- Ahead (L)") "Ahead" 1.0 0 "S- Ahead (L)")
     ("T_Signals" "Msec" ("S- Ahead (R)") "Ahead" 1.0 0 "S- Ahead (R)")
     ("T_Signals" "Msec" ("S- RTIGA") "RTIGA" 1.0 0 "S- RTIGA")
     ("T_Signals" "Msec" ("S- LT Filter") "Left Turn Filter" 1.0 0 "S- LT Filter")
     ("T_Signals" "Msec" ("S- Cycle") "Cycle Signal" 1.0 0 "S- Cycle")
     ("T_Signals" "Msec" ("S- Cycle Filter") "Green Cycle Aspect" 1.0 0 "S- Cycle Filter")
     ("T_Signals" "Msec" ("S- Tram") "Tram Signal" 1.0 0 "S- Tram")
     ("T_Signals" "Msec" ("S- Bus") "Bus Signal" 1.0 0 "S- Bus")))
   ("KeyHeadingPedSigs" "HeadingEnablPedSigs" ReturnSignalLayer
    (("T_Signals" "Mped" ("Far sided Ped") "Far Sided" 0.75 0 "Far sided Ped")
     ("T_Signals" "Mped" ("Far sided Toucan (L)") "Far Sided Toucan" 0.75 0 "Far sided Toucan (L)")
     ("T_Signals" "Mped" ("Far sided Toucan (R)") "Far Sided Toucan" 0.75 0 "Far sided Toucan (R)")
     ("T_Signals" "Mped" ("Near Side + PBU") "Puffin and PBU" 0.75 0 "Near Side + PBU")
     ("T_Signals" "Mped" ("Near Side (2) + PBU") "PBU and High Level Repeater" 0.75 0 "Near Side (2) + PBU")
     ("T_Signals" "Mped" ("Near Side + PBU + Cycle") "Near Sided Toucan" 0.75 0 "Near Side + PBU + Cycle")
     ("T_Signals" "Mped" ("Near Side (2) + PBU + Cycle") "Near Sided Toucan + Repeater" 0.75 0 "Near Side (2) + PBU + Cycle")
     ("T_Signals" "Mped" ("Far sided Ped + Countdown (L)") "Far Sided Ped + Countdown" 0.75 0 "Far sided Ped + Countdown (L)")
     ("T_Signals" "Mped" ("Far sided Ped + Countdown (R)") "Far Sided Ped + Countdown" 0.75 0 "Far sided Ped + Countdown (R)")
     ("T_Signals" "Mped" ("Far sided Equestrian") "Far Sided Equestrian" 0.75 0 "Far sided Equestrian")
     ("T_Signals" "Mped" ("Near Side Equestrian") "Near Sided Equestrian" 0.75 0 "Near Side Equestrian")
     ("T_Signals" "Mped" ("Near Side Equestrian + PBU") "Near Sided Equestrian and PBU" 0.75 0 "Near Side Equestrian + PBU")))
   ("KeyHeadingSignalEquip" "HeadingEnableSignalEquip" ReturnSignalLayer
    (("T_Signals" "Extension Bracket" nil "Extension Bracket" 2.0 0 "Extension Bracket 1m")
     ("T_Signals" "Mpbu" ("Tactile Motor - NO") "Push Button Unit" 1.0 0 "Tactile Motor - NO")
     ("T_Signals" "Mpbu" ("Tactile Motor - YES (Left)" "Tactile Motor - YES (Right)") "Push Button With Tactile" 1.0 0 "Tactile Motor - YES (Left)")
     ("T_Signals" "Mcont" ("Generic Controller" "telent Large 690x450mm" "telent Small 500x450mm" "Siemens Large 715x380mm" "Siemens Small 460x340mm" "Dyniq Large 740x380mm" "Dyniq Small 695x325mm") "Controller" 1.0 0 "Generic Controller")
     ("T_Signals" "Mcont" ("Generic Controller with BT Access") "Controller with BT Access" 0.8 0 "Generic Controller with BT Access")
     ("T_Signals" "Mcont" ("Urban 64 Controller") "Urban 64 Controller" 1.0 0 "Urban 64 Controller")
     (CABLE "Power") (CABLE "Data")
     ("T_Signals" "Msc" nil "Solar Cell" 1.0 0 nil)
     ("T_Signals" "HLouvers" nil "Horizontal Louvre" 1.5 180 "H Green")
     ("T_Signals" "VLouvers" nil "Vertical Louvre" 1.5 180 "V Red")
     ("T_Signals" "TunnelHood" nil "Tunnel Hood" 1.5 180 "Red")
     ("T_Signals" "MiniSigsBoxSignNew" nil "Box Sign" 1.0 0 "TL" nil ("NLT"))))
   ("KeyHeadingDetection" "HeadingEnableDetection" ReturnSignalLayer
    (("T_Signals" "Mcam" ("MVD1") "Vehicle" 1.0 0 "MVD1")
     ("T_Signals" "Mcam" ("MVD2") "On-Crossing" 1.0 0 "MVD2")
     ("T_Signals" "Mcam" ("MVD3") "Stop Line" 1.0 0 "MVD3")
     ("T_Signals" "Mcam" ("MVD4") "Above Ground Detector" 1.0 0 "MVD4")
     ("T_Signals" "Mcam" ("Kerb side") "Kerb Side" 1.0 0 "Kerb side")
     (LOOP)))
   ("KeyHeadingMiscallaneous" "HeadingEnableMiscallaneous" ReturnFurnitureLayer
    (("Generated" "Pole_Number" nil "Pole Number" 0.8 :abs ("1") ReturnPoleNumberLayer)
     ("Generated" "Phase_Letter" nil "Phase Letter" 0.7 :abs ("A") PHASE)
     ("T_Furniture" "ESP" nil "Electricity Service Pillar" 1.0 -90 "Top Left")
     (TACTILE)
     ("T_Furniture" "Yellow Globe" nil "Yellow Globe (Zebra Crossing)" 1.5 0 nil ReturnGlobeLayer)
     ("T_Furniture" "Railing" nil "Pedestrian Railing" 1.5 0 "1m")
     ("T_Furniture" "Lamp Column" nil "Lamp Column" 1.0 0 "6m Single Arm" ReturnLampLayer)
     ("T_Furniture" "Temporary Base" nil "NAL Temporary Pole Base" 0.5 0 nil)
     ("T_Furniture" "Bollard" ("Keep Left") "Keep Left Bollard" 2.0 180 "Keep Left")
     ("T_Furniture" "Bollard" ("Keep Right") "Keep Right Bollard" 2.0 180 "Keep Right")
     ("T_Furniture" "Bollard" ("No Entry") "No Entry Bollard" 2.0 180 "No Entry")))
   ("KeyHeadingDucting" "HeadingEnableDucting" ReturnDuctLayer
    (("T_Ducting" "Mpbx" ("Retension Socket") "NAL Retention Socket" 2.0 0 "Retension Socket")
     ("T_Ducting" "Mpbx" ("Socket 1") "Pole Box" 2.0 180 "Socket 1")
     ("T_Ducting" "Mpbx" ("Socket 2") "Pole Socket" 2.0 0 "Socket 2")
     ("T_Ducting" "Mlbx" ("Square") "Loop Box Standard" 1.0 0 "Square")
     ("T_Ducting" "Mlbx" ("Hexagonal") "Loop Box Hexagonal" 1.0 0 "Hexagonal")
     ("T_Ducting" "MagChamber" nil "Magnetometer Chamber" 3.0 -90 nil)
     ("T_Ducting" "Mbox" ("900 x 900") "900mm x 900mm Chamber" 1.0 0 "900 x 900")
     ("T_Ducting" "Mbox" ("600 x 450") "600mm x 450mm Chamber" 1.0 0 "600 x 450")
     ("T_Ducting" "Mbox" ("450 x 450") "450mm x 450mm Chamber" 1.0 0 "450 x 450")
     ("T_Ducting" "Mbox" ("300 x 300") "300mm x 300mm Chamber" 1.0 0 "300 x 300")
     ("T_Ducting" "Mbox" ("900 x 900 Twin Wall") "900mm x 900mm Twin Wall Chamber" 1.0 0 "900 x 900 Twin Wall")
     ("T_Ducting" "Mbox" ("600 x 450 Twin Wall") "600mm x 450mm Twin Wall Chamber" 1.0 0 "600 x 450 Twin Wall")
     ("T_Ducting" "Mbox" ("450 x 450 Twin Wall") "450mm x 450mm Twin Wall Chamber" 1.0 0 "450 x 450 Twin Wall")
     ("T_Ducting" "Mbox" ("300 x 300 Twin Wall") "300mm x 300mm Twin Wall Chamber" 1.0 0 "300 x 300 Twin Wall")
     (DUCT "1") (DUCT "2") (DUCT "3") (DUCT "4") (DUCT "5") (DUCT "6") (DUCT "7") (DUCT "8") (DUCT "9")
     (DUCT "O") (DUCT "X")))
  )
)

;; <key sizes: made by Tools/make_key_sizes.py>
;; (block centre-x centre-y width height), at scale 1 and rotation 0
(setq *ms-key-box* '(
  ("Mpole-Standard Pole" 0.000 0.000 0.480 0.480)
  ("Mpole-Crank Pole" 0.000 0.400 0.480 1.280)
  ("Mpole-Stub Pole" 0.000 0.000 0.480 0.480)
  ("Mpole-Wide Base" 0.000 0.000 0.800 0.800)
  ("Mpole-Wide Base + Low Level Access" 0.000 0.070 0.800 0.940)
  ("Mpole-Urban 64 Block" 0.000 0.000 1.000 1.000)
  ("Mast Arm-Mast Arm 4m" 0.000 1.905 0.480 4.290)
  ("Mast Arm-Mast Arm 4m Rotating" 0.017 1.681 1.408 4.737)
  ("Mpri-P- F Green" 0.000 2.000 0.800 4.000)
  ("Mpri-P- RTA" -0.200 2.225 1.200 4.450)
  ("Mpri-P- LTA" 0.200 2.225 1.200 4.450)
  ("Mpri-P- Ahead (L)" 0.325 2.100 1.450 4.200)
  ("Mpri-P- Ahead (R)" -0.325 2.100 1.450 4.200)
  ("Mpri-P- RTIGA" 0.000 2.000 1.600 4.000)
  ("Mpri-P- LT Filter" 0.000 2.000 1.600 4.000)
  ("Mpri-P- Cycle" 0.000 2.200 0.800 4.400)
  ("Mpri-P- Cycle Filter" 0.475 2.000 1.750 4.000)
  ("Mpri-P- Tram" 0.000 2.000 0.800 4.000)
  ("Mpri-P- Bus" 0.000 2.350 1.350 4.700)
  ("Mllcs" 0.430 1.000 1.360 2.000)
  ("Mwigwag" 0.000 2.012 4.387 4.025)
  ("Msec-S- F Green" 0.000 2.000 1.226 4.000)
  ("Msec-S- RTA" -0.094 2.225 1.413 4.450)
  ("Msec-S- LTA" 0.094 2.225 1.413 4.450)
  ("Msec-S- Ahead (L)" 0.219 2.100 1.663 4.200)
  ("Msec-S- Ahead (R)" -0.219 2.100 1.663 4.200)
  ("Msec-S- RTIGA" 0.000 2.000 1.600 4.000)
  ("Msec-S- LT Filter" 0.000 2.000 1.600 4.000)
  ("Msec-S- Cycle" 0.000 2.200 1.226 4.400)
  ("Msec-S- Cycle Filter" 0.369 2.000 1.963 4.000)
  ("Msec-S- Tram" 0.000 2.000 1.226 4.000)
  ("Msec-S- Bus" 0.000 2.350 1.350 4.700)
  ("Mped-Far sided Ped" 0.000 1.791 1.165 3.582)
  ("Mped-Far sided Toucan (L)" 0.850 1.791 2.865 3.582)
  ("Mped-Far sided Toucan (R)" -0.850 1.791 2.865 3.582)
  ("Mped-Near Side + PBU" -0.000 0.821 1.400 1.641)
  ("Mped-Near Side (2) + PBU" -0.000 1.233 1.400 2.466)
  ("Mped-Near Side + PBU + Cycle" 0.573 0.821 2.547 1.641)
  ("Mped-Near Side (2) + PBU + Cycle" 0.573 1.233 2.547 2.466)
  ("Mped-Far sided Ped + Countdown (L)" 0.808 1.791 2.780 3.582)
  ("Mped-Far sided Ped + Countdown (R)" -0.808 1.791 2.780 3.582)
  ("Mped-Far sided Equestrian" 0.000 2.200 1.000 4.400)
  ("Mped-Near Side Equestrian" 0.000 1.230 1.000 2.460)
  ("Mped-Near Side Equestrian + PBU" 0.000 1.230 1.400 2.460)
  ("Extension Bracket-Extension Bracket 1m" 0.000 0.671 0.140 0.868)
  ("Mpbu-Tactile Motor - NO" 0.000 0.528 1.400 0.576)
  ("Mpbu-Tactile Motor - YES (Left)" 0.189 0.842 1.777 1.204)
  ("Mcont-Generic Controller" 0.000 0.827 1.500 1.654)
  ("Mcont-Generic Controller with BT Access" 0.167 0.827 1.834 1.654)
  ("Mcont-Urban 64 Controller" 0.000 0.571 0.800 1.143)
  ("Msc" 0.697 1.750 1.393 3.500)
  ("HLouvers-H Green" -0.000 4.475 0.800 0.750)
  ("VLouvers-V Red" -0.000 4.475 0.800 0.750)
  ("TunnelHood-Red" -0.000 4.475 0.800 0.750)
  ("MiniSigsBoxSignNew-TL" -1.500 2.500 3.000 1.000)
  ("Mcam-MVD1" 0.000 1.600 0.600 3.200)
  ("Mcam-MVD2" 0.000 1.412 1.248 2.824)
  ("Mcam-MVD3" 0.000 1.550 1.248 3.100)
  ("Mcam-MVD4" 0.000 1.639 1.451 3.278)
  ("Mcam-Kerb side" 0.000 1.175 1.000 2.350)
  ("Pole_Number" 0.000 0.000 2.000 2.000)
  ("Phase_Letter" 0.000 0.000 2.000 2.000)
  ("ESP-Top Left" -0.828 0.297 1.807 0.745)
  ("Yellow Globe" 0.000 0.000 0.600 0.600)
  ("Railing-1m" 0.000 0.600 0.100 1.200)
  ("Lamp Column-6m Single Arm" 0.000 0.657 0.300 1.485)
  ("Temporary Base" 0.001 0.000 2.606 2.608)
  ("Bollard-Keep Left" 0.000 -0.292 0.450 0.583)
  ("Bollard-Keep Right" 0.000 -0.292 0.450 0.583)
  ("Bollard-No Entry" 0.000 -0.325 0.450 0.650)
  ("Mpbx-Retension Socket" -0.000 0.149 0.500 0.805)
  ("Mpbx-Socket 1" 0.000 0.585 0.400 0.700)
  ("Mpbx-Socket 2" 0.000 0.264 0.550 0.360)
  ("Mlbx-Square" 0.000 0.300 0.400 0.600)
  ("Mlbx-Hexagonal" 0.000 0.300 0.400 0.600)
  ("MagChamber" 0.000 0.000 0.590 0.590)
  ("Mbox-900 x 900" 0.000 0.000 1.000 1.000)
  ("Mbox-600 x 450" 0.000 0.250 1.000 1.500)
  ("Mbox-450 x 450" 0.000 0.000 1.000 1.000)
  ("Mbox-300 x 300" 0.000 0.000 1.000 1.000)
  ("Mbox-900 x 900 Twin Wall" 0.000 0.000 1.120 1.120)
  ("Mbox-600 x 450 Twin Wall" 0.000 0.250 1.120 1.620)
  ("Mbox-450 x 450 Twin Wall" 0.000 0.000 1.120 1.120)
  ("Mbox-300 x 300 Twin Wall" 0.000 0.000 1.120 1.120)
  ("TactilePaving" -1.000 0.000 2.000 0.800)))
;; </key sizes>

(setq *ms-key-default-headings*
  '(("KeyHeadingPoles" . "Poles") ("KeyHeadingPrimarySigs" . "Primary Signals")
    ("KeyHeadingSecondarySigs" . "Secondary Signals") ("KeyHeadingPedSigs" . "Pedestrian Signals")
    ("KeyHeadingSignalEquip" . "Signal Equipment") ("KeyHeadingDetection" . "Detection")
    ("KeyHeadingMiscallaneous" . "Miscellaneous") ("KeyHeadingDucting" . "Ducting")))

;; names of the blocks on the drawing, with those inside combined MS- blocks.
;; The symbols of a key don't count, or an old key would keep itself full.
(defun ms-key-names (/ names)
  (ms-inv-all)
  (foreach b *ms-inv* (if (not (member (strcase (car b)) names)) (setq names (cons (strcase (car b)) names))))
  names)

(defun ms-key-present (item names / base trig)
  (cond
    ((equal item '(LOOP)) (ssget "_X" (list '(0 . "LWPOLYLINE") (cons 8 (ReturnLoopLayer)))))
    ((equal item '(TACTILE)) (ms-key-tactile names))
    ((eq (car item) 'DUCT)
     (ssget "_X" (list '(0 . "LWPOLYLINE,LINE") (cons 8 (ReturnDuctLayer)) (cons 6 (strcat "Duct" (cadr item))))))
    ((eq (car item) 'CABLE) (ssget "_X" (list '(0 . "LINE") (cons 8 (ms-u64-layer (cadr item))))))
    (T
     (setq base (nth 1 item) trig (nth 2 item))
     (if trig
       (vl-some (function (lambda (s) (member (strcase (strcat base "-" s)) names))) trig)
       (vl-some (function (lambda (n) (or (= n (strcase base)) (wcmatch n (strcat (strcase base) "-*"))))) names))))
)
;; tactile paving: anything on its layer but the symbols of a key
(defun ms-key-tactile (names / ss i d k keys)
  (setq keys (ms-key-texts))
  (if (setq ss (ssget "_X" (list (cons 8 (ms-getd "TactileLayer" "MS_TactilePaving")))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)) i (1+ i))
        (if (not (and (= (cdr (assoc 0 d)) "INSERT") (ms-key-skip d keys))) (setq k T)))))
  k)

;; what the key shows: ((heading (item ...)) ...), the enabled sections only
(defun ms-key-find (/ names out items labs lab)
  (setq names (ms-key-names))
  (foreach sec *ms-key-sections*
    (setq items nil labs nil)
    (if (ms-bool (nth 1 sec))
      (foreach it (nth 3 sec)
        (setq lab (ms-key-label it))
        (if (and (not (member lab labs)) (ms-key-present it names))
          (setq items (cons it items) labs (cons lab labs)))))
    (if items
      (setq out (cons (list (ms-getd (nth 0 sec) (cdr (assoc (nth 0 sec) *ms-key-default-headings*)))
                            (reverse items) (nth 2 sec)) out))))
  (reverse out))
(defun ms-key-label (it)
  (cond ((equal it '(LOOP)) "Loop Detector") ((equal it '(TACTILE)) "Tactile Paving")
        ((eq (car it) 'DUCT) (if (wcmatch (cadr it) "#") (strcat (cadr it) " Way Duct") (strcat "Duct " (cadr it))))
        ((eq (car it) 'CABLE) (strcat "Overhead " (cadr it) " Cable"))
        (T (nth 3 it))))

;; Each symbol is put in a block of its own, MSKey-..., based at its centre, so
;; it can be placed by its centre and is never counted as equipment. Returns
;; (block width height scale rotation), the size as it will be placed.
(defun ms-key-wrap (it layfn sc rot / name lay box cx cy w h e a f old)
  (cond
    ((equal it '(LOOP))
     (setq name "MSKey-Loop" lay (ReturnLoopLayer) f (ms-scale) a 0.0 cx 1.5 cy 0.5 w 3.0 h 1.0)
     (ms-layer lay (ReturnLoopColour))
     (command "_.pline" (list 0.0 0.0) "_W" 0.1 0.1 (list 3.0 0.0) (list 3.0 1.0) (list 0.0 1.0) "_C")
     (setq e (entlast)))
    ((equal it '(TACTILE))
     (setq name "MSKey-TactilePaving" f sc a (- rot 90) cx 0.0 cy 0.0 w 1.0 h 1.0)
     (ms-layer (ms-getd "TactileLayer" "MS_TactilePaving") (ms-colour "TactileColour" 1))
     ;; from the file only the first time: CADCraft asks before redefining a block
     (command "-insert" (if (tblsearch "BLOCK" "TactilePaving") "TactilePaving" (ms-path "CADCraft/Blocks/T_Signals/TactilePaving.dwg"))
              (list 0.0 0.0) 1 1 0)
     (setq e (entlast) box (assoc "TactilePaving" *ms-key-box*)))
    ;; a duct is drawn at its real size, as its linetype doesn't scale with a
    ;; block: one repeat of the linetype (4.7 m) puts its number in the middle
    ((eq (car it) 'DUCT)
     (setq name (strcat "MSKey-Duct" (cadr it)) f 1.0 a 0.0 w (* 4.7 (ms-scale)) h (* 0.7 (ms-scale)) cx (* 0.5 w) cy 0.0)
     (T_Ducting) (T_Dline (strcat "Duct" (cadr it)))
     (ms-pline (list (list 0.0 0.0) (list w 0.0)) 0.0 nil)
     (setq e (entlast))
     (command "_.chprop" e "" "_LT" (strcat "Duct" (cadr it)) "_LW" *ms-duct-lw* "_S" (if (> L_Scale 0) (ms-scale) 1.0) ""))
    ((eq (car it) 'CABLE)
     (setq name (strcat "MSKey-Overhead" (cadr it)) f 1.0 a 0.0 w (* 4.7 (ms-scale)) h (* 0.7 (ms-scale)) cx (* 0.5 w) cy 0.0)
     (setq e (ms-u64-line (cadr it) (list 0.0 0.0) (list w 0.0))))
    (T
     (setq lay (cond ((ms-u64-key it))
                     ((= (nth 7 it) 'PHASE) (ms-getd "PhaseLetterLayer" "MS_PhaseLetter"))
                     ((nth 7 it) (eval (list (nth 7 it))))
                     (T (eval (list layfn)))))
     (if (not (tblsearch "LAYER" lay)) (command "-layer" "make" lay ""))
     (setvar "clayer" lay)
     (setq f (* sc (nth 4 it)) a (if (eq (nth 5 it) (quote :abs)) 0.0 (+ rot (nth 5 it))))
     (setq name (if (and (ms-states (nth 1 it)) (= 'STR (type (nth 6 it)))) (strcat (nth 1 it) "-" (nth 6 it)) (nth 1 it))
           box (assoc name *ms-key-box*) name (strcat "MSKey-" name))
     (setq e (ms-insert-at (nth 0 it) (nth 1 it) (if (and (ms-states (nth 1 it)) (= 'STR (type (nth 6 it)))) (nth 6 it))
                           (list 0.0 0.0) 1.0 0 (if (nth 8 it) (nth 8 it) (if (listp (nth 6 it)) (nth 6 it)))))))
  (if box (setq cx (nth 1 box) cy (nth 2 box) w (nth 3 box) h (nth 4 box)))
  (if (null w) (setq cx 0.0 cy 0.0 w 1.0 h 1.0))
  (ms-key-block name (list cx cy) (ssadd e))
  (setq a (* a (/ pi 180.0)))
  (list name
        (* f (+ (* w (abs (cos a))) (* h (abs (sin a)))))
        (* f (+ (* w (abs (sin a))) (* h (abs (cos a)))))
        f (ms-deg a)))
;; the layer of an Urban 64 symbol: its own, or, for one the Signals tab has too, the
;; Urban 64 tab's when nothing of the kind was drawn from the Signals tab
(defun ms-u64-key (it / b k l)
  (setq b (nth 1 it)
        k (cond ((= b "Pole_Number") "PoleNumbers") ((= b "Phase_Letter") "PhaseLetters") ((= (car it) "T_Signals") "Signals")))
  (if (and k (setq l (ms-u64-layer k)) (ssget "_X" (list '(0 . "INSERT") (cons 8 l)))
           (or (wcmatch (if (= 'STR (type (nth 6 it))) (nth 6 it) "") "Urban 64*")
               (not (ssget "_X" (list '(0 . "INSERT") (cons 8 (cond ((= k "PoleNumbers") (ReturnPoleNumberLayer))
                                                                    ((= k "PhaseLetters") (ms-getd "PhaseLetterLayer" "MS_PhaseLetter"))
                                                                    (T (ReturnSignalLayer)))))))))
    (progn (ms-u64-set k) l)))
;; make a block of ss, or make it again
(defun ms-key-block (name pt ss)
  (if (tblsearch "BLOCK" name)
    (command "_.-block" name "_Y" pt ss "")
    (command "_.-block" name pt ss "")))
(defun ms-key-put (wr pt)
  (setvar "attreq" 0)
  (command "_.-insert" (car wr) pt (nth 3 wr) (nth 3 wr) (nth 4 wr))
  (entlast))

(defun ms-key-text (pt h style txt)
  (entmake (list '(0 . "TEXT") (cons 8 (ms-getd "KeyLayer" "MS_Key")) (list 10 (car pt) (cadr pt) 0.0)
                 (list 11 (car pt) (cadr pt) 0.0) (cons 40 h) (cons 1 txt) (cons 7 style) '(72 . 0) '(73 . 2))))

;; ---- the key as a list: symbols and text, top left at pt -----------------
(defun ms-key-list (secs pt sc rot th / x y sp wsecs ws symw rh plain bold first title body)
  (setq sp (* (ms-num "KeySpacing" 1.1) (ms-scale)) x (car pt) y (cadr pt) symw 0.0 first T)
  (setq plain (if (tblsearch "STYLE" "Mini_Signals_Arial") "Mini_Signals_Arial" (getvar "textstyle"))
        bold (if (tblsearch "STYLE" "Mini_Signals_Arial_Bold") "Mini_Signals_Arial_Bold" plain))
  (foreach s secs
    (setq ws (mapcar '(lambda (it) (cons (ms-key-label it) (ms-key-wrap it (caddr s) sc rot))) (cadr s)))
    (foreach w ws (setq symw (max symw (nth 2 w))))
    (setq wsecs (cons (cons (car s) ws) wsecs)))
  (ms-layer (ms-getd "KeyLayer" "MS_Key") (ms-colour "KeyColour" 7))
  (foreach s (reverse wsecs)
    (if first (setq first nil) (setq y (- y (* 0.8 sp))))             ; a gap between sections
    (setq y (- y (* 0.75 sp)))
    (ms-key-text (list x y) th bold (car s))
    (setq y (- y (* 0.75 sp)))
    (foreach w (cdr s)
      (setq rh (max (* 1.5 sp) (+ (nth 3 w) (* 0.4 sp))))             ; room for a tall symbol
      (setq y (- y (* 0.5 rh)))
      (ms-key-put (cdr w) (list (+ x (* 0.5 symw)) y))
      (ms-key-text (list (+ x symw sp) y) th plain (car w))
      (setq y (- y (* 0.5 rh)))))
  (if (ms-bool "HeadingEnableSpInstructions")
    (progn
      (setq title (ms-getd "HeadingTitleSpInstructions" "") body (ms-getd "HeadingBodySpInstructions" ""))
      (if (not first) (setq y (- y (* 0.8 sp))))
      (if (/= title "")
        (progn (setq y (- y (* 0.75 sp))) (ms-key-text (list x y) th bold title) (setq y (- y (* 0.75 sp)))))
      (if (/= body "")
        (command "_.mtext" (list x (- y (* 0.4 sp))) "_H" th "_W" (max (* th 21.7) (+ symw sp (* th 12.0))) body "")))))

;; ---- the key as a table, in the style of the schedules -------------------
;; text broken into lines of at most n characters; a break already there is kept
(defun ms-key-breaks (txt / k out)
  (while (setq k (vl-string-search "\\P" txt))
    (setq out (cons (substr txt 1 k) out) txt (substr txt (+ k 3))))
  (reverse (cons txt out)))
(defun ms-key-words (txt / k out)
  (while (setq k (vl-string-search " " txt))
    (setq out (cons (substr txt 1 k) out) txt (substr txt (+ k 2))))
  (reverse (cons txt out)))
(defun ms-key-wrap-text (txt n / out l)
  (foreach p (ms-key-breaks txt)
    (setq l nil)
    (foreach w (ms-key-words p)
      (cond ((null l) (setq l w))
            ((<= (+ (strlen l) 1 (strlen w)) n) (setq l (strcat l " " w)))
            (T (setq out (cons l out) l w))))
    (setq out (cons (if l l "") out)))
  (reverse out))

;; pt: top left corner. With *ms-tab-into* set, that table is refilled and the
;; block of symbols blk (its insert) is made again where it is.
(defun ms-key-table (secs pt sc rot th blk / lay col symw w2 rows hs ws wr title body lines x y all e ss name tbl i hd n ts)
  (setq lay (ms-getd "KeyLayer" "MS_Key") col (ms-colour "KeyColour" 7) symw (* 0.9 th (strlen "Symbol")) w2 (* 0.9 th 11))
  (foreach s secs
    (setq rows (cons (list "Head" (strcase (car s)) "" nil) rows) hs (cons (* 2.0 th) hs))
    (setq w2 (max w2 (- (* 0.9 th (strlen (car s))) symw)))
    (foreach it (cadr s)
      (setq wr (ms-key-wrap it (caddr s) sc rot))
      (setq symw (max symw (cadr wr)) w2 (max w2 (* 0.8 th (strlen (ms-key-label it)))))
      (setq rows (cons (list "Item" "" (ms-key-label it) wr) rows)
            hs (cons (max (* 2.0 th) (+ (caddr wr) (* 0.7 th))) hs))))
  (setq symw (+ symw (* 1.2 th)) w2 (+ w2 (* 2.0 th)))
  (if (ms-bool "HeadingEnableSpInstructions")
    (progn
      (setq title (ms-getd "HeadingTitleSpInstructions" "")
            body (if *ms-key-notes* *ms-key-notes* (ms-getd "HeadingBodySpInstructions" "")))
      (if (/= title "") (setq rows (cons (list "Head" (strcase title) "" nil) rows) hs (cons (* 2.0 th) hs)))
      (if (/= body "")
        (progn
          (setq lines (ms-key-wrap-text body (fix (/ (+ symw w2 (- th)) (* 0.62 th)))))
          (setq rows (cons (list "Note" (ms-tab-join lines "\\P") "" nil) rows)
                hs (cons (* th (+ 0.6 (* 1.7 (length lines)))) hs))))))
  (setq rows (reverse rows) *ms-tab-heights* (reverse hs))
  ;; a new table starts as a stub, then is filled like an old one, which lets
  ;; each row have its own height
  (if (null *ms-tab-into*)
    (progn
      (ms-layer lay col)
      (setq e (entlast) ts (getvar "ctablestyle"))
      (ms-run-script (list (strcat "tablestyle {\"name\":\"Mini_Signals_Key\",\"textHeight\":" (ms-jnum (ms-tab-base))
                                   ",\"margin\":" (ms-jnum (* 0.3 th)) ",\"current\":true}")
                           (strcat "table {\"at\":[" (ms-jnum (car pt)) "," (ms-jnum (cadr pt))
                                   "],\"rows\":1,\"cols\":1,\"title\":\"KEY\",\"header\":[\"Symbol\"],\"cells\":[[\"\"]]}")))
      (setq tbl (ms-tab-done e))
      (if ts (vl-catch-all-apply 'setvar (list "ctablestyle" ts)))
      (if tbl (setq *ms-tab-into* (list tbl 3 1 "KEY")))))
  (if (null *ms-tab-into*)
    (princ "\nCADCraft did not make the table.")
    (progn
      (setq tbl (car *ms-tab-into*) *ms-tab-widths* (list symw w2))
      (ms-tab-make nil th lay col "KEY" '("Symbol" "Description")
                   (mapcar '(lambda (x) (list (car x) (if (cadddr x) (cadr x) "") (caddr x))) rows) "Mini_Signals_Key")
      ;; headings and notes run across both columns; their text goes in once they do (see ms-tab-title)
      (setq hd (ms-json (ms-ent-handle tbl)) i 2 lines nil)
      (foreach x rows
        (if (null (cadddr x))
          (setq lines (cons (strcat "table.merge {\"handle\":" hd ",\"row\":" (itoa i) ",\"col\":0,\"rows\":1,\"cols\":2}") lines)
                lines (cons (strcat "table.set {\"handle\":" hd ",\"row\":" (itoa i) ",\"col\":0,\"text\":" (ms-json (cadr x)) "}") lines)))
        (setq i (1+ i)))
      (if lines (ms-run-script (reverse lines)))
      ;; the symbols, over their cells, as one block based at the table's corner
      (setq y (- (cadr pt) (* th (+ (/ 44.0 15.0) 2.0))) x (+ (car pt) (* 0.5 symw)) ss (ssadd) i 0)
      (ms-layer lay col)
      (foreach r rows
        (if (cadddr r) (ssadd (ms-key-put (cadddr r) (list x (- y (* 0.5 (nth i *ms-tab-heights*))))) ss))
        (setq y (- y (nth i *ms-tab-heights*)) i (1+ i)))
      (if (> (sslength ss) 0)
        (progn
          (ms-key-block (setq name (strcat "MSKeyTable-" (ms-ent-handle tbl))) pt ss)
          (if (null blk)
            (progn
              (command "_.-insert" name pt 1 1 0)
              (ms-run-script (list (strcat "group {\"handles\":[" hd "," (ms-json (ms-ent-handle (entlast)))
                                           "],\"description\":\"Mini Signals key\"}")))))))
      (setq n 0)
      (foreach r rows (if (cadddr r) (setq n (1+ n))))
      (princ (strcat "\nKey: " (itoa n) " symbols."))
      tbl)))

;; the inserts holding the symbols of a key table; name nil = of every one
(defun ms-key-tabblocks (name / ss i e out)
  (if (setq ss (ssget "_X" '((0 . "INSERT"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq e (ssname ss i) i (1+ i))
        (if (wcmatch (strcase (cdr (assoc 2 (entget e)))) (if name (strcase name) "MSKEYTABLE-*")) (setq out (cons e out))))))
  out)

(defun c:KeyBuild (/ ipt secs sc rot th *ms-tab-into* *ms-tab-heights* *ms-tab-widths* *ms-key-notes*)
  (oldstuff) (ms-abs-angles)
  (ms-run-script (list "select {\"clear\":true}"))      ; -BLOCK would take what is selected too
  (ms-textstyle)
  (setq secs (ms-key-find)
        sc (* (ms-num "KeyScale" 1.0) (ms-scale))
        rot (ms-deg (ms-num "KeyRotation" 1.57))
        th (* (ms-num "KeyTextHeight" 0.5) (ms-scale)))
  (if (null secs) (princ "\nThere is nothing on the drawing to put in the key (or its headings are off in Settings)."))
  (setvar "osmode" 0)
  (cond
    ((null secs) nil)
    ((= (strcase (ms-getd "KeyStyle" "List")) "TABLE")
     (if (setq ipt (getpoint "\nTop left corner of the key (it replaces the old key table): "))
       (progn
         (foreach e (ms-key-tabblocks nil) (entdel e))
         (ms-tab-erase (ms-getd "KeyLayer" "MS_Key"))
         (ms-key-table secs (ms-2d ipt) sc rot th nil))))
    ((setq ipt (getpoint "\nTop left corner of the key: "))
     (ms-key-list secs (ms-2d ipt) sc rot th)))
  (oldback)
)

;; MSUpdateTable on a key: d is what ms-up-read found
(defun ms-key-update (d / bs secs recs l notes *ms-tab-heights* *ms-tab-widths* *ms-key-notes*)
  (setq bs (ms-key-tabblocks (strcat "MSKeyTable-" (ms-ent-handle (car d)))))
  (cond
    ((/= (length bs) 1)
     (princ "\nThe symbols belonging to this key can't be told apart (it has been copied, or they were deleted), so it was left alone. Place a new one with Key Builder."))
    ((null (setq secs (ms-key-find)))
     (princ "\nThere is nothing on the drawing to put in the key now, so it was left alone."))
    (T
     (ms-abs-angles)
     ;; notes typed into the table are kept
     (setq recs (nth 5 d))
     (while recs
       (if (= (strcase (car (car recs))) (strcase (ms-getd "HeadingTitleSpInstructions" ""))) (setq notes (car (cadr recs))))
       (setq recs (cdr recs)))
     (if (and notes (/= notes "")
              (/= (ms-tab-join (ms-key-breaks notes) " ") (ms-tab-join (ms-key-breaks (ms-getd "HeadingBodySpInstructions" "")) " ")))
       (setq *ms-key-notes* notes))
     (setq *ms-tab-into* d)
     (ms-key-table secs (ms-2d (cdr (assoc 10 (entget (car bs))))) (* (ms-num "KeyScale" 1.0) (ms-scale))
                   (ms-deg (ms-num "KeyRotation" 1.57)) (* (ms-num "KeyTextHeight" 0.5) (ms-scale)) (car bs))
     T)))

;;; ==========================================================================
;;;  Start up (AddDocEvent in the DLL)
;;; ==========================================================================


(if (and (ms-bool "UnitsCheck") (= (getvar "insunits") 0))
  (princ "\nMini Signals works best when the drawing units are set (Millimetres or Metres). Use UNITS to set them.")
)

;;; ==========================================================================
;;;  Equipment schedule (MSSchedule): counts the equipment on the drawing and
;;;  places a table, and saves a CSV copy beside a saved drawing.
;;;  - blocks are counted by name, including those inside combined MS- blocks
;;;  - ducts (lines on the duct layer) are totalled in metres by duct type
;;;  - loops (closed polylines on the loop layer) are counted by shape
;;; ==========================================================================

;; section, order and description of the blocks scheduled under their own name
(setq *ms-sched-items* '(
  ("Mpole" "Signal equipment" 10 "Signal pole")
  ("Mast Arm" "Signal equipment" 11 "Mast arm")
  ("Extension Bracket" "Signal equipment" 12 "Extension bracket")
  ("Mpri" "Signal equipment" 20 "Primary signal head")
  ("Msec" "Signal equipment" 21 "Secondary signal head")
  ("Mllcs" "Signal equipment" 22 "Low level cycle signal")
  ("Mped" "Signal equipment" 23 "Pedestrian / cycle signal")
  ("Mwigwag" "Signal equipment" 24 "Wig wag signal")
  ("TunnelHood" "Signal equipment" 30 "Tunnel hood")
  ("HLouvers" "Signal equipment" 31 "Horizontal louvre")
  ("VLouvers" "Signal equipment" 32 "Vertical louvre")
  ("MiniSigsBoxSignNew" "Signal equipment" 33 "Box sign")
  ("Mpbu" "Signal equipment" 40 "Push button unit")
  ("Mcam" "Signal equipment" 41 "Above ground detector")
  ("Mcont" "Signal equipment" 50 "Controller")
  ("Mbox" "Ducting" 10 "Duct chamber")
  ("Mlbx" "Ducting" 11 "Loop box")
  ("Mpbx" "Ducting" 12 "Pole box")
  ("MagChamber" "Ducting" 13 "Magnetometer chamber")
  ("Bollard" "Street furniture" 10 "Bollard")
  ("ESP" "Street furniture" 11 "ESP")
  ("Railing" "Street furniture" 12 "Railing")
  ("Yellow Globe" "Street furniture" 13 "Yellow globe (zebra crossing)")
  ("Lamp Column" "Street furniture" 14 "Lamp column")
  ("Signals Ahead" "Permanent signs" 50 "Signals Ahead")
  ("New Signals Ahead" "Temporary signs" 90 "New Signals Ahead")
))
;; block folders of signs, with their section
(setq *ms-sched-signs* '(("T_Signs" "Permanent signs") ("T_Advisory" "Advisory signs")
                         ("T_Temp" "Temporary signs") ("T_TM" "Traffic management signs")))
(setq *ms-sched-sections* '("Signal equipment" "Ducting" "Detector loops" "Street furniture"
                            "Permanent signs" "Advisory signs" "Temporary signs" "Traffic management signs"))
;; the type column is left blank for these (their state is not a type)
(setq *ms-sched-notype* '("MiniSigsBoxSignNew"))

;; (base state) of a block name, using the known multi-state bases
(defun ms-sched-split (n / r)
  (foreach s *ms-states*
    (if (and (null r) (> (strlen n) (1+ (strlen (car s))))
             (= (strcase (substr n 1 (1+ (strlen (car s))))) (strcase (strcat (car s) "-"))))
      (setq r (list (car s) (substr n (+ 2 (strlen (car s))))))))
  (if r r (list n nil)))

;; a state as a type: without the "P- " / "S- " the head states start with
(defun ms-sched-type (st)
  (cond ((null st) "")
        ((wcmatch st "P- *,S- *") (substr st 4))
        (T st)))

;; The symbols of a key are not equipment. Older versions put each one's text a
;; spacing to the right of it and half a spacing down, on the key layer.
(defun ms-key-texts (/ ss i d out)
  (if (setq ss (ssget "_X" (list '(0 . "TEXT") (cons 8 (ms-getd "KeyLayer" "MS_Key")))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)) i (1+ i))
        (if (/= 2 (cdr (assoc 73 d)))             ; the present key's text is centred on its line
          (setq out (cons (ms-2d (cdr (assoc 10 d))) out))))))
  out)
(defun ms-key-symbol (p keys / dx dy k)
  (foreach q keys
    (setq dx (- (car q) (car p)) dy (- (cadr p) (cadr q)))
    (if (and (> dx 0) (> dy 0) (< dx (* 10.0 (ms-scale))) (< (abs (- dx (* 2.0 dy))) (* 0.01 dx))) (setq k T)))
  k)

;; The tables are of the Urban 64 equipment only, or of everything but it: the
;; Urban 64 row's buttons and the others. *ms-u64-scope* is "ONLY" or "NOT" and the
;; Urban 64 layers, set by the commands; nil (the key, checks, 3D drive) is everything.
(setq *ms-u64-scope* nil)
(defun ms-u64-scope (s / out l)
  (foreach k '("Signals" "PhaseLetters" "PoleNumbers" "Visibility")
    ;; one given a usual layer's name in Settings can't tell them apart
    (setq l (strcase (ms-u64-layer k)))
    (if (not (member l (mapcar 'strcase (list (ReturnSignalLayer) (ReturnPoleNumberLayer) (ms-getd "PhaseLetterLayer" "MS_PhaseLetter")))))
      (setq out (cons l out))))
  (cons s out))
(defun ms-u64-only () (= (car *ms-u64-scope*) "ONLY"))
;; is this block reference Urban 64 equipment: on one of its layers, or its block or controller?
(defun ms-u64-is (d / l)
  (setq l (strcase (cdr (assoc 8 d))))
  (or (member l (cdr *ms-u64-scope*)) (wcmatch l "MS_URBAN64_*")
      (wcmatch (strcase (cdr (assoc 2 d))) "MPOLE-URBAN 64*,MCONT-URBAN 64*")))
;; the block references a table leaves out: a key's symbols, and those out of its scope
(defun ms-tab-skip (d keys)
  (or (ms-key-skip d keys)
      (if *ms-u64-scope* (if (ms-u64-only) (not (ms-u64-is d)) (ms-u64-is d)))))
(defun ms-u64-none () (if (ms-u64-only) "Urban 64" "Mini Signals"))

;; a block reference that is only a key's symbol: one of the key's own blocks,
;; or, on a key made by an older version, one placed beside its text
(defun ms-key-skip (d keys)
  (or (wcmatch (strcase (cdr (assoc 2 d))) "MSKEY-*,MSKEYTABLE-*")
      (ms-key-symbol (cdr (assoc 10 d)) keys)))

;; counts every block reference, looking inside MS- combined blocks
(defun ms-sched-blocks (/ ss i d keys)
  (setq *ms-sched-n* nil keys (ms-key-texts))
  (if (setq ss (ssget "_X" '((0 . "INSERT"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)))
        (if (not (ms-tab-skip d keys)) (ms-sched-add (cdr (assoc 2 d)) 0))
        (setq i (1+ i)))))
  *ms-sched-n*)

(defun ms-sched-add (n depth / b e d c)
  ;; the first version of this sign had no choice of wording
  (if (= n "Signal Timings Changed") (setq n "Changes Ahead-Signal timings changed"))
  (if (wcmatch (strcase n) "MS-*")
    (if (and (< depth 10) (setq b (tblsearch "BLOCK" n)))
      (progn (setq e (cdr (assoc -2 b)))
        (while e
          (setq d (entget e))
          (if (= (cdr (assoc 0 d)) "INSERT") (ms-sched-add (cdr (assoc 2 d)) (1+ depth)))
          (setq e (entnext e)))))
    (if (setq c (assoc n *ms-sched-n*))
      (setq *ms-sched-n* (subst (cons n (1+ (cdr c))) c *ms-sched-n*))
      (setq *ms-sched-n* (cons (cons n 1) *ms-sched-n*)))))

;; drawings in the sign folders that are not scheduled as signs
(setq *ms-sched-notsigns* '("Cone" "Traffic Barrier" "Sign Symbolic" "Signals Out"))
;; the sign folder a block comes from, or nil
(defun ms-sched-signcat (n / r)
  (foreach c *ms-sched-signs*
    (if (and (null r) (not (member n *ms-sched-notsigns*)) (findfile (ms-path (strcat "CADCraft/Blocks/" (car c) "/" n ".dwg"))))
      (setq r c)))
  r)

;; the corners of a loop, or nil for a loop's tail: a loop is closed, or drawn
;; with its two ends together
(defun ms-loop-pts (e / d pts)
  (setq d (entget e) pts (ms-pline-pts e))
  (cond
    ((and (> (length pts) 3) (equal (car pts) (last pts) (* 0.01 (ms-scale)))) (reverse (cdr (reverse pts))))
    ((= 1 (logand 1 (cdr (assoc 70 d)))) pts)))
;; the shape of a closed four-sided loop, with some give for one traced from a
;; survey. A square one is a MOVA diamond if it is 1.7 m corner to corner.
(defun ms-loop-kind (pts / a b c d s1 s2 s3 s4 sq box m)
  (setq a (nth 0 pts) b (nth 1 pts) c (nth 2 pts) d (nth 3 pts))
  (setq s1 (distance a b) s2 (distance b c) s3 (distance c d) s4 (distance d a))
  (defun sq (p q r / x1 y1 x2 y2)       ; is the corner at q square?
    (setq x1 (- (car p) (car q)) y1 (- (cadr p) (cadr q)) x2 (- (car r) (car q)) y2 (- (cadr r) (cadr q)))
    (< (abs (+ (* x1 x2) (* y1 y2))) (* 0.09 (distance p q) (distance r q))))     ; within 5 degrees
  (setq box (and (sq d a b) (sq a b c) (sq b c d)) m (* 1.7 (ms-scale)))
  (cond
    ((or (inters a b c d T) (inters b c d a T)) "Butterfly loop")
    ((and (equal s1 s2 (* 0.04 s1)) (equal s2 s3 (* 0.04 s1)) (equal s3 s4 (* 0.04 s1))
          (or (not box) (equal (distance a c) m (* 0.03 m)) (equal (distance b d) m (* 0.03 m)))) "MOVA loop")
    (box "Rectangular loop")
    (T "Chevron loop")))

;; rows: (section order item type qty unit)
(defun ms-sched-rows (/ rows n bs it sc e d i ss pts k lt len ducts c loops tot)
  (setq sc (ms-scale))
  ;; blocks
  (foreach nc (ms-sched-blocks)
    (setq n (car nc) bs (ms-sched-split n))
    (cond
      ((setq it (assoc (car bs) *ms-sched-items*))
       (setq rows (cons (list (cadr it) (caddr it) (cadddr it)
                              (if (member (car bs) *ms-sched-notype*) "" (ms-sched-type (cadr bs)))
                              (cdr nc) "No.") rows)))
      ((setq it (ms-sched-signcat n))
       (setq rows (cons (list (cadr it) 50 (car bs) (if (cadr bs) (cadr bs) "") (cdr nc) "No.") rows)))))
  ;; ducts, in metres by duct type
  (if (and (not (ms-u64-only))
           (setq ss (ssget "_X" (list '(-4 . "<OR") '(0 . "LWPOLYLINE") '(0 . "LINE") '(-4 . "OR>")
                                      (cons 8 (ReturnDuctLayer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq e (ssname ss i) d (entget e) i (1+ i))
        (setq lt (cdr (assoc 6 d)))
        (if (or (null lt) (not (wcmatch (strcase lt) "DUCT*"))) (setq lt "Duct (other)"))
        (setq len (/ (ms-curve-length e) sc))
        (if (setq c (assoc lt ducts))
          (setq ducts (subst (cons lt (+ (cdr c) len)) c ducts))
          (setq ducts (cons (cons lt len) ducts))))))
  (setq tot 0.0)
  (foreach dc ducts
    (setq k (substr (car dc) 5))                     ; "1".."9", "O", "X"
    (if (and (= (strlen k) 1) (wcmatch k "#"))
      (setq tot (+ tot (* (atoi k) (cdr dc)))))
    (setq rows (cons (list "Ducting" 20 "Duct run"
                           (cond ((and (= (strlen k) 1) (wcmatch k "#")) (strcat k (if (= k "1") " way" " ways")))
                                 ((= (car dc) "Duct (other)") "Other linetype")
                                 (T (strcat "Duct " k)))
                           (cdr dc) "m") rows)))
  (if (> tot 0)
    (setq rows (cons (list "Ducting" 21 "Total duct (each way counted)" "" tot "m") rows)))
  ;; overhead cables, in metres along the ground
  (foreach k '("Power" "Data")
    (if (and (/= (car *ms-u64-scope*) "NOT") (setq ss (ssget "_X" (list '(0 . "LINE") (cons 8 (ms-u64-layer k))))))
      (progn (setq i 0 len 0.0)
        (repeat (sslength ss) (setq len (+ len (/ (ms-curve-length (ssname ss i)) sc)) i (1+ i)))
        (setq rows (cons (list "Signal equipment" 51 "Overhead cable" k len "m") rows)))))
  ;; loops, by shape; their tails are not loops
  (if (and (not (ms-u64-only)) (setq ss (ssget "_X" (list '(0 . "LWPOLYLINE") (cons 8 (ReturnLoopLayer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq pts (ms-loop-pts (ssname ss i)) i (1+ i))
        (setq k (cond ((null pts) nil)
                      ((= (length pts) 4) (ms-loop-kind pts))
                      ((= (length pts) 8) "Speed loop pair (SA/SD)")
                      (T "Loop (other shape)")))
        (if k
          (if (setq c (assoc k loops))
            (setq loops (subst (cons k (1+ (cdr c))) c loops))
            (setq loops (cons (cons k 1) loops)))))))
  (foreach lc loops (setq rows (cons (list "Detector loops" 10 (car lc) "" (cdr lc) "No.") rows)))
  ;; in section order, then by order, item and type
  (vl-sort rows
    (function (lambda (x y / sx sy)
      (setq sx (vl-position (car x) *ms-sched-sections*) sy (vl-position (car y) *ms-sched-sections*))
      (cond ((/= sx sy) (< sx sy))
            ((/= (cadr x) (cadr y)) (< (cadr x) (cadr y)))
            ((/= (caddr x) (caddr y)) (< (caddr x) (caddr y)))
            (T (< (cadddr x) (cadddr y))))))))

(defun ms-sched-qty (r)
  (if (= (nth 5 r) "m") (strcat (itoa (fix (+ (nth 4 r) 0.999))) " m") (itoa (nth 4 r))))

;; ---- the schedule as a CADCraft table ----
;; CADCraft's table commands take their settings as JSON, which Lisp can't pass
;; to (command ...), so the commands are written to a script file and run with
;; SCRIPT. Returns the table, or nil if CADCraft made none (the caller then
;; draws the schedule from TEXT and LINEs instead).
(defun ms-json (s / out i ch)
  (setq out "" i 1)
  (while (<= i (strlen s))
    (setq ch (substr s i 1) i (1+ i))
    (setq out (strcat out (cond ((= ch "\\") "\\\\") ((= ch "\"") "\\\"") (T ch)))))
  (strcat "\"" out "\""))
(defun ms-jnum (x) (rtos x 2 6))
(defun ms-run-script (lines / path f)
  (setq path (ms-path "CADCraft/ms-schedule.scr"))
  (if (setq f (open path "w"))
    (progn (foreach l lines (write-line l f)) (close f)
           (command "_.script" path) T)))
(defun ms-ent-handle (e / s)
  (setq s (vl-princ-to-string e))            ; "<Entity name: 11e>"
  (vl-string-trim " >" (substr s (+ 2 (vl-string-search ":" s)))))

;; The script lines that start a table: a new one at pt, or, for MSUpdateTable,
;; the table in *ms-tab-into* (entity rows columns title) emptied and refilled
;; where it is. *ms-tab-heights*: a height for each row of cells, refilling only.
;; ms-tab-title puts the title in afterwards. heads: text for each column; cells: ((text ...) ...); w: width.
(setq *ms-tab-into* nil *ms-tab-heights* nil *ms-tab-widths* nil)
(defun ms-tab-start (pt w h heads cells lay / hd out i j oc or)
  (if (null *ms-tab-into*)
    (list (strcat "table {\"at\":[" (ms-jnum (car pt)) "," (ms-jnum (cadr pt)) "],\"rows\":" (itoa (length cells))
                  ",\"cols\":" (itoa (length heads)) ",\"colWidth\":" (ms-jnum w) ",\"rowHeight\":" (ms-jnum (* 2.0 h))
                  ",\"title\":\" \",\"header\":[" (ms-jlist heads) "],\"cells\":["
                  (apply 'strcat (cdr (apply 'append (mapcar '(lambda (c) (list "," (strcat "[" (ms-jlist c) "]"))) cells))))
                  "]}"))
    (progn
      (setq hd (strcat "{\"handle\":" (ms-json (ms-ent-handle (car *ms-tab-into*))))
            or (cadr *ms-tab-into*) oc (caddr *ms-tab-into*))
      (setq out (list (strcat "table.unmerge " hd ",\"row\":0,\"col\":0}")
                      (strcat "properties.set {\"handles\":[" (ms-json (ms-ent-handle (car *ms-tab-into*)))
                              "],\"layer\":" (ms-json lay) "}")))
      ;; new rows and columns go in before the old ones come out: a table can't be empty.
      ;; The rows go in above the old ones: deleting row 0 would lose the table's title setting
      (foreach x (append (reverse (if *ms-tab-heights* *ms-tab-heights* (mapcar '(lambda (c) (* 2.0 h)) cells))) (list (* 2.0 h)))
        (setq out (cons (strcat "table.insertrow " hd ",\"row\":0,\"height\":" (ms-jnum x) "}") out)))
      (setq out (cons (strcat "table.insertrow " hd ",\"row\":0,\"height\":" (ms-jnum (* h (/ 44.0 15.0))) "}") out))
      (repeat or (setq out (cons (strcat "table.deleterow " hd ",\"row\":" (itoa (+ 2 (length cells))) "}") out)))
      (repeat (length heads) (setq out (cons (strcat "table.insertcol " hd ",\"width\":" (ms-jnum w) "}") out)))
      (repeat oc (setq out (cons (strcat "table.deletecol " hd ",\"col\":0}") out)))
      (setq i 0)
      (foreach c (cons (list " ") (cons heads cells))
        (setq out (cons (strcat "table.cellstyle " hd ",\"style\":\"\",\"row\":" (itoa i) "}") out) j 0)
        (foreach x c
          (if (/= x "")
            (setq out (cons (strcat "table.set " hd ",\"row\":" (itoa i) ",\"col\":" (itoa j) ",\"text\":" (ms-json x) "}") out)))
          (setq j (1+ j)))
        (setq i (1+ i)))
      (if (cdr heads)
        (setq out (cons (strcat "table.merge " hd ",\"row\":0,\"col\":0,\"rows\":1,\"cols\":" (itoa (length heads)) "}") out)))
      (reverse out))))
;; A table keeps the text height its style had when it was made, and draws each
;; cell in proportion to it. So the style's own height never changes (500 mm)
;; and the cell styles carry the height in Settings; an update can then change it.
(defun ms-tab-base () (* 0.5 (ms-scale)))
(defun ms-jlist (l / s)
  (foreach x l (setq s (if s (strcat s "," (ms-json x)) (ms-json x))))
  (if s s ""))
;; The title goes in once the table has all its columns: from after 0.22.1 CADCraft makes a
;; row taller when its text needs it and never shorter again, and in one column the title wraps.
(defun ms-tab-title (hd title)
  (strcat "table.set {\"handle\":" hd ",\"row\":0,\"col\":0,\"text\":" (ms-json title) "}"))
;; Those versions also want room above and below the text: with this much a row of twice the
;; text height stays as it is. The text is in the middle, so it is drawn no differently.
(defun ms-tab-gap (h) (strcat ",\"marginV\":" (ms-jnum (* 0.15 h))))
;; the table the script made (e0 = the last entity before it) or refilled
(defun ms-tab-done (e0 / e)
  (if *ms-tab-into* (car *ms-tab-into*)
    (progn (setq e (entlast)) (if (and e (not (equal e e0))) e))))

(defun ms-sched-layer () (if (ms-u64-only) (ms-u64-layer "Schedule") (ms-getd "ScheduleLayer" "MS_Schedule")))
(defun ms-sched-title () (if (ms-u64-only) "URBAN 64 EQUIPMENT SCHEDULE" "EQUIPMENT SCHEDULE"))
(defun ms-sched-cadtable (rows pt h / bold plain cw cwb ind w1 w2 w3 n e0 tbl hd lines r i sec
                          oldts st cells)
  (setq plain (if (tblsearch "STYLE" "Mini_Signals_Arial") "Mini_Signals_Arial" "Standard")
        bold (if (tblsearch "STYLE" "Mini_Signals_Arial_Bold") "Mini_Signals_Arial_Bold" plain)
        st "Mini_Signals_Schedule" oldts (getvar "ctablestyle"))
  ;; column widths from generous character widths
  (setq cw (* 0.8 h) cwb (* 0.9 h) ind (* 1.6 h))
  (setq w1 (* cwb 4) w2 (* cwb 4) w3 (* cwb 3))
  (foreach r rows
    (setq w1 (max w1 (+ ind (* cw (strlen (caddr r)))) (* cwb (strlen (car r))))
          w2 (max w2 (* cw (strlen (cadddr r))))
          w3 (max w3 (* cw (strlen (ms-sched-qty r))))))
  (setq w1 (+ w1 h) w2 (+ w2 h) w3 (+ w3 (* 2 h)))
  (setq w1 (max w1 (- (+ (* cwb 1.3 (strlen (ms-sched-title))) (* 2 h)) w2 w3)))   ; room for the title
  ;; the data rows: a heading row for each section, then its items
  (foreach r rows
    (if (/= sec (car r))
      (setq sec (car r) cells (cons (list (strcase sec) "" "" "Section") cells)))
    (setq cells (cons (list (caddr r) (cadddr r) (ms-sched-qty r) "Item") cells)))
  (setq cells (reverse cells) n (length cells))
  ;; 1: the table style and a one-column table holding the first column
  (setq e0 (entlast))
  (ms-run-script
    (append (list
      (strcat "tablestyle {\"name\":" (ms-json st) ",\"textHeight\":" (ms-jnum (ms-tab-base))
              ",\"margin\":" (ms-jnum (* 0.3 h)) ",\"current\":true}")
      (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Title\",\"textStyle\":"
              (ms-json bold) ",\"textHeight\":" (ms-jnum (* 1.3 h)) (ms-tab-gap h) ",\"align\":\"MC\"}")
      (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Header\",\"textStyle\":"
              (ms-json bold) ",\"textHeight\":" (ms-jnum h) (ms-tab-gap h) ",\"align\":\"ML\"}")
      (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Data\",\"textStyle\":"
              (ms-json plain) ",\"textHeight\":" (ms-jnum h) (ms-tab-gap h) ",\"align\":\"ML\"}")
      (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Section\",\"textStyle\":"
              (ms-json bold) ",\"textHeight\":" (ms-jnum h) (ms-tab-gap h) ",\"align\":\"ML\"}")
      (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Item\",\"textStyle\":"
              (ms-json plain) ",\"textHeight\":" (ms-jnum h) (ms-tab-gap h) ",\"align\":\"ML\",\"marginH\":"
              (ms-jnum ind) "}"))
      (ms-tab-start pt w1 h '("Item") (mapcar '(lambda (c) (list (car c))) cells)
                    (ms-sched-layer))))
  (setq tbl (ms-tab-done e0))
  (if tbl
    (progn
      ;; 2: the other two columns, their text, the row styles, the title across all three
      (setq hd (ms-json (ms-ent-handle tbl)) i 2)
      (setq lines                        ; built back to front, reversed below
        (reverse (list
          (strcat "table.insertcol {\"handle\":" hd ",\"width\":" (ms-jnum w2) "}")
          (strcat "table.insertcol {\"handle\":" hd ",\"width\":" (ms-jnum w3) "}")
          (strcat "table.set {\"handle\":" hd ",\"row\":1,\"col\":1,\"text\":\"Type\"}")
          (strcat "table.set {\"handle\":" hd ",\"row\":1,\"col\":2,\"text\":\"Qty\"}"))))
      (foreach c cells
        (if (= (cadddr c) "Section")
          (setq lines (cons (strcat "table.cellstyle {\"handle\":" hd ",\"style\":\"Section\",\"row\":"
                                    (itoa i) "}") lines))
          (setq lines (append (list (strcat "table.cellstyle {\"handle\":" hd ",\"style\":\"Item\",\"row\":"
                                            (itoa i) ",\"col\":0}")
                                    (strcat "table.set {\"handle\":" hd ",\"row\":" (itoa i)
                                            ",\"col\":1,\"text\":" (ms-json (cadr c)) "}")
                                    (strcat "table.set {\"handle\":" hd ",\"row\":" (itoa i)
                                            ",\"col\":2,\"text\":" (ms-json (caddr c)) "}"))
                              lines)))
        (setq i (1+ i)))
      (setq lines (append (reverse lines)
                          (list (strcat "table.merge {\"handle\":" hd ",\"row\":0,\"col\":0,\"rows\":1,\"cols\":3}")
                                (ms-tab-title hd (if *ms-tab-into* (cadddr *ms-tab-into*) (ms-sched-title))))))
      (ms-run-script lines)
      (if oldts (vl-catch-all-apply 'setvar (list "ctablestyle" oldts)))   ; put the user's style back
      tbl)
    (progn (if oldts (vl-catch-all-apply 'setvar (list "ctablestyle" oldts))) nil)))

;; the table as TEXT and LINEs, top left at pt. Layer and colour from the
;; settings (ScheduleLayer, ScheduleColour); headings in bold when the drawing
;; has the ribbon's bold style, items indented under their section heading.
(defun ms-sched-table (rows pt h / lay x0 y w1 w2 w3 wt sec cw cwb ln tx tb bold plain ind)
  (setq lay (ms-sched-layer))
  (ms-layer lay (ms-colour "ScheduleColour" 7))
  (ms-textstyle)
  (setq plain (getvar "textstyle")
        bold (if (tblsearch "STYLE" "Mini_Signals_Arial_Bold") "Mini_Signals_Arial_Bold" plain))
  (setq cw (* 0.8 h) cwb (* 0.9 h) ind (* 2.0 h))   ; generous character widths; item indent
  (setq w1 (* cw 12) w2 (* cw 6) w3 (* cw 6))
  (foreach r rows
    (setq w1 (max w1 (+ ind (* cw (strlen (caddr r)))) (* cwb (strlen (car r))))
          w2 (max w2 (* cw (strlen (cadddr r))))
          w3 (max w3 (* cw (strlen (ms-sched-qty r))))))
  (setq w1 (+ w1 (* 2 h)) w2 (+ w2 (* 2 h)) w3 (+ w3 (* 2 h)) wt (+ w1 w2 w3))
  (setq w1 (max w1 (- (* cwb 1.3 (strlen (ms-sched-title))) w2 w3 (- (* 2 h)))))  ; room for the title
  (setq wt (+ w1 w2 w3))
  (setq x0 (car pt) y (cadr pt))
  (defun ln (a b) (entmake (list '(0 . "LINE") (cons 8 lay) (cons 10 a) (cons 11 b))))
  (defun tx (x yy s ht st)
    (entmake (list '(0 . "TEXT") (cons 8 lay) (cons 10 (list x yy 0.0)) (cons 40 ht) (cons 1 s)
                   (cons 7 st))))
  (ln (list x0 y) (list (+ x0 wt) y))
  (tx (+ x0 h) (- y (* 1.7 h)) (ms-sched-title) (* 1.3 h) bold)
  (setq y (- y (* 2.6 h)))
  (ln (list x0 y) (list (+ x0 wt) y))
  (tx (+ x0 h) (- y (* 1.4 h)) "Item" h bold)
  (tx (+ x0 w1 h) (- y (* 1.4 h)) "Type" h bold)
  (tx (+ x0 w1 w2 h) (- y (* 1.4 h)) "Qty" h bold)
  (setq y (- y (* 2.0 h)))
  (ln (list x0 y) (list (+ x0 wt) y))
  (foreach r rows
    (if (/= sec (car r))
      (progn (setq sec (car r))
        (tx (+ x0 h) (- y (* 1.5 h)) (strcase sec) h bold)
        (setq y (- y (* 2.1 h)))
        (ln (list x0 y) (list (+ x0 wt) y))))
    (tx (+ x0 h ind) (- y (* 1.4 h)) (caddr r) h plain)
    (tx (+ x0 w1 h) (- y (* 1.4 h)) (cadddr r) h plain)
    (tx (+ x0 w1 w2 h) (- y (* 1.4 h)) (ms-sched-qty r) h plain)
    (setq y (- y (* 2.0 h)))
    (ln (list x0 y) (list (+ x0 wt) y)))
  (ln (list x0 (cadr pt)) (list x0 y))
  (ln (list (+ x0 wt) (cadr pt)) (list (+ x0 wt) y))
  (ln (list (+ x0 w1) (- (cadr pt) (* 2.6 h))) (list (+ x0 w1) y))
  (ln (list (+ x0 w1 w2) (- (cadr pt) (* 2.6 h))) (list (+ x0 w1 w2) y)))

(defun ms-csv-field (s)
  (if (or (vl-string-search "," s) (vl-string-search "\"" s))
    (strcat "\"" (ms-csv-quote s) "\"") s))
(defun ms-csv-quote (s / i out c)
  (setq i 1 out "")
  (while (<= i (strlen s))
    (setq c (substr s i 1) out (strcat out (if (= c "\"") "\"\"" c)) i (1+ i)))
  out)

(defun ms-sched-csv (rows / path f)
  (if (/= (getvar "dwgprefix") "")
    (progn
      (setq path (strcat (getvar "dwgprefix") (vl-filename-base (getvar "dwgname")) (if (ms-u64-only) " - Urban 64" " -") " Equipment Schedule.csv"))
      (if (setq f (open path "w"))
        (progn
          (write-line "Section,Item,Type,Quantity,Unit" f)
          (foreach r rows
            (write-line (strcat (ms-csv-field (car r)) "," (ms-csv-field (caddr r)) "," (ms-csv-field (cadddr r)) ","
                                (if (= (nth 5 r) "m") (rtos (nth 4 r) 2 1) (itoa (nth 4 r))) "," (nth 5 r)) f))
          (close f)
          path)))))

;; the schedule's table, message and CSV; pt is nil when the old one is refilled
(defun ms-sched-place (rows pt / h path)
  (setq h (* (/ (ms-num "ScheduleTextHeight" 500.0) 1000.0) (ms-scale)))  ; text height, mm
  (ms-layer (ms-sched-layer) (ms-colour (if (ms-u64-only) "Urban64ScheduleColour" "ScheduleColour") 7))
  (if (and (not (ms-sched-cadtable rows pt h)) pt)
    (ms-sched-table rows pt h))           ; no table made: TEXT and LINEs
  (princ (strcat "\nEquipment schedule: " (itoa (length rows)) " lines."))
  (if (setq path (ms-sched-csv rows))
    (princ (strcat "\nCSV saved as " path))
    (princ "\nSave the drawing to have a CSV copy of the schedule saved beside it.")))

(defun c:MSSchedule () (ms-sched-cmd "NOT"))
(defun c:U64MSSchedule () (ms-sched-cmd "ONLY"))
(defun ms-sched-cmd (scope / *ms-u64-scope* rows pt)
  (oldstuff)
  (setq *ms-u64-scope* (ms-u64-scope scope) rows (ms-sched-rows))
  (if (null rows)
    (princ (strcat "\nNo " (ms-u64-none) " equipment found on the drawing."
                   (if (ms-u64-only) "" " (Urban 64 equipment has its own schedule.)")))
    (progn
      (setvar "osmode" 0)
      (if (setq pt (getpoint "\nTop left corner of the schedule: "))
        (ms-sched-place rows (ms-2d pt)))))
  (oldback)
  (princ)
)

;; ---------------------------------------------------------------------------
;; Intergreen helper: Traffic Signs Manual chapter 6 (2019), 6.5 to 6.7.
;; The paths of every phase are drawn first, as lines or polylines (arcs
;; allowed), each starting at its stop line (traffic) or kerb (pedestrian,
;; drawn along the middle of the crossing, kerb to kerb). MSIntergreen then
;; asks for the paths of each phase in turn and works out every pair whose
;; paths cross:
;;   traffic to traffic (6.6.2): at each crossing point, the distance along the
;;     losing phase's path minus the distance along the gaining phase's path;
;;     the largest is 'x';
;;   traffic to a pedestrian crossing (6.6.7): x is the distance along the
;;     traffic path to the furthest line of studs (the crossing point plus
;;     half the crossing width);
;;   Table 6-1 gives the intergreen for x (x rounded to the nearest metre);
;;   pedestrian to traffic (6.7.2, 6.7.3): the phase's longest crossing / the
;;     walking speed (1.2 m/s, or 1.0, 11.7) + 2 s, rounded up.
;; Each result is written as a label on the intergreen layer, e.g.
;;   "A to C: x = 17 m, intergreen 6 s"
;; and the matrix is built from those labels (so a label edited by hand
;; changes the matrix the next time MSIntergreenTable is run).
;; ---------------------------------------------------------------------------
;; paths, numbered conflict points and calculations; the matrix has its own layer
(defun ms-ig-layer () (ms-getd "IntergreenLayer" "MS_Intergreen"))
(defun ms-ig-matrix-layer () (ms-getd "IntergreenMatrixLayer" "MS_Intergreen_Matrix"))
(defun ms-ig-height () (* (/ (ms-num "IntergreenTextHeight" 500.0) 1000.0) (ms-scale)))
(defun ms-ig-f1 (x) (rtos x 2 1))

;; Table 6-1; nil above 73 m (beyond the table)
(defun ms-ig-lookup (x / m)
  (setq m (fix (+ x 0.5)))                 ; to the nearest metre
  (cond ((<= m 9) 5) ((<= m 18) 6) ((<= m 27) 7) ((<= m 37) 8) ((<= m 46) 9)
        ((<= m 55) 10) ((<= m 64) 11) ((<= m 73) 12) (T nil)))

(defun ms-ig-text (pt s h)
  (entmake (list '(0 . "TEXT") (cons 8 (ms-ig-layer)) (cons 10 (list (car pt) (cadr pt) 0.0))
                 (cons 40 h) (cons 1 s) (cons 7 (getvar "textstyle")))))

;; a path as ((point distance-from-its-start) ...), arcs as short chords
(defun ms-ig-path (e / d vb out p b pts tot q)
  (setq d (entget e))
  (if (= (cdr (assoc 0 d)) "LINE")
    (setq pts (list (ms-2d (cdr (assoc 10 d))) (ms-2d (cdr (assoc 11 d)))))
    (progn
      (foreach x d
        (cond ((= (car x) 10) (if p (setq vb (cons (cons p b) vb))) (setq p (ms-2d (cdr x)) b 0.0))
              ((= (car x) 42) (setq b (cdr x)))))
      (if p (setq vb (cons (cons p 0.0) vb)))
      (setq pts (ms-yb-flatten (reverse vb)))))
  (setq tot 0.0)
  (foreach p pts
    (if q (setq tot (+ tot (distance q p))))
    (setq out (cons (list p (/ tot (ms-scale))) out) q p))
  (reverse out))

(defun ms-ig-length (path) (cadr (last path)))

;; where two paths cross: ((point distance-along-p distance-along-q) ...)
(defun ms-ig-cross (pp qp / a b c d x out)
  (while (cdr pp)
    (setq a (car pp) b (cadr pp) c qp)
    (while (cdr c)
      (if (setq x (inters (car a) (car b) (car (car c)) (car (cadr c)) T))
        (setq x (ms-2d x)
              out (cons (list x (+ (cadr a) (/ (distance (car a) x) (ms-scale)))
                                (+ (cadr (car c)) (/ (distance (car (car c)) x) (ms-scale))))
                        out)))
      (setq c (cdr c)))
    (setq pp (cdr pp)))
  out)

;; conflict points of this run: ((number point) ...); a point within 0.1 m of one
;; already found gets its number
(defun ms-ig-num (p / r)
  (foreach c *ms-ig-pts* (if (and (null r) (< (distance p (cadr c)) (* 0.1 (ms-scale)))) (setq r (car c))))
  (if (null r) (setq r (1+ (length *ms-ig-pts*)) *ms-ig-pts* (append *ms-ig-pts* (list (list r p)))))
  r)
(defun ms-ig-numlist (cr / ns s)
  (foreach c cr (if (not (member (setq c (ms-ig-num (car c))) ns)) (setq ns (cons c ns))))
  (setq s "")
  (foreach n (vl-sort ns '<) (setq s (strcat s (if (= s "") "" ", ") "(" (itoa n) ")")))
  s)
;; a numbered circle at a conflict point
(defun ms-ig-point (p n h)
  (entmake (list '(0 . "CIRCLE") (cons 8 (ms-ig-layer)) (list 10 (car p) (cadr p) 0.0) (cons 40 (* 0.65 h))))
  (entmake (list '(0 . "TEXT") (cons 8 (ms-ig-layer)) (list 10 (car p) (cadr p) 0.0) (list 11 (car p) (cadr p) 0.0)
                 (cons 40 (* 0.5 h)) (cons 1 (itoa n)) (cons 7 (getvar "textstyle")) '(72 . 1) '(73 . 2))))
;; erase what an earlier run placed on the intergreen layer: everything there
;; but the paths (the labels, numbered circles and the matrix table, whose
;; type Lisp can't read, so it is erased through CADCraft's Quick Select)
(defun ms-ig-clear (/ ss i e)
  (if (setq ss (ssget "_X" (list (cons 8 (ms-ig-layer)))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq e (ssname ss i) i (1+ i))
        (if (not (member (cdr (assoc 0 (entget e))) '("LINE" "LWPOLYLINE"))) (entdel e)))))
  (ms-ig-erase-table))
;; the old matrix: Lisp can't find a table, so CADCraft's own Quick Select does
(defun ms-ig-erase-table (/ d)
  ;; a throwaway point is selected first, so the erase always has something to
  ;; erase: an erase with nothing selected stops the script and breaks the next one
  (entmake (list '(0 . "POINT") (cons 8 (ms-ig-layer)) '(10 0.0 0.0 0.0)))
  (setq d (ms-ent-handle (entlast)))
  (ms-run-script (list (strcat "select {\"handles\":[" (ms-json d) "]}")
                       (strcat "qselect {\"type\":\"Table\",\"layer\":" (ms-json (ms-ig-matrix-layer)) ",\"mode\":\"append\"}")
                       ;; and one left on the intergreen layer by an earlier version
                       (strcat "qselect {\"type\":\"Table\",\"layer\":" (ms-json (ms-ig-layer)) ",\"mode\":\"append\"}")
                       "erase.selection {}"
                       "select {\"clear\":true}")))

;; a picked path shows in the intergreen colour; *ms-ig-col* keeps ((entity . its own colour) ...)
;; set an entity's colour number (256 = ByLayer); a new 62 group has to go in
;; the common part, after the layer, or CADCraft ignores it
(defun ms-set-colour (e c / d out)
  (setq d (entget e))
  (if (assoc 62 d)
    (entmod (subst (cons 62 c) (assoc 62 d) d))
    (progn
      (foreach x d
        (setq out (cons x out))
        (if (= (car x) 8) (setq out (cons (cons 62 c) out))))
      (entmod (reverse out)))))
(defun ms-ig-colour (e / c)
  (setq c (cdr (assoc 62 (entget e))))
  (setq *ms-ig-col* (cons (cons e (if c c 256)) *ms-ig-col*))
  (ms-set-colour e (ms-colour "IntergreenColour" 6)))
(defun ms-ig-uncolour ()
  (foreach ec *ms-ig-col* (if (entget (car ec)) (ms-set-colour (car ec) (cdr ec))))
  (setq *ms-ig-col* nil))
(defun ms-ig-trap (msg) (ms-ig-uncolour) (trap1 msg))

;; headless tests only: the next of the selections given in *ms-ig-test*
(defun ms-ig-test-pop (/ r) (setq r (car *ms-ig-test*) *ms-ig-test* (cdr *ms-ig-test*)) r)

;; one path picked by the user, as a selection; nil when Enter is pressed.
;; CADCraft asks again by itself after a click that misses
(defun ms-ig-select (msg / es ss)
  (while (and (null ss) (setq es (entsel msg)))
    (if (member (cdr (assoc 0 (entget (car es)))) '("LINE" "LWPOLYLINE"))
      (setq ss (ssadd (car es) (ssadd)))
      (princ "\nThat is not a line or polyline.")))
  ss)

(defun ms-ig-next-letter (s)
  (if (and (= (strlen s) 1) (< (ascii s) 90)) (chr (1+ (ascii s))) ""))

(defun c:MSIntergreen (/ h phases name kind w ss i e paths used mine msg def go placed v lp gp n cr x d best s ig len res pt mtx calc)
  (oldstuff)
  (setvar "osmode" 0)
  (ms-textstyle)
  (setq h (ms-ig-height) def "A" go T *ms-ig-col* nil)
  (setq *error* ms-ig-trap)              ; a cancel or error puts the paths' colours back
  ;; ---- the paths of each phase in turn: Enter takes the next letter, and
  ;; Enter again with no path picked ends the phases
  (while go
    (setq name (strcase (getstring (strcat "\nPhase letter of the next paths <" def ">: "))))
    (if (= name "") (setq name def))
    (if (assoc name phases)
      (princ (strcat "\nPhase " name " has already been selected."))
      (progn
        ;; CADCraft's selection ends after one pick, so paths are picked one at a time
        (setq paths nil ss T)
        (while ss
          (setq msg (strcat "\nSelect " (if paths "another path" "a path") " of phase " name
                            (if paths (strcat " (" (itoa (length paths)) " so far, Enter when done)")
                                (if phases " (Enter with none picked when all phases are done)"
                                           " (traffic: drawn from its stop line; pedestrian: along the crossing, kerb to kerb)"))
                            ": "))
          (if (setq ss (if *ms-ig-test*      ; for headless tests only: the selections in turn, nil to finish a phase
                         (progn (princ msg) (ms-ig-test-pop))
                         (ms-ig-select msg)))
            (progn (setq i 0)
              (repeat (sslength ss)
                (setq e (ssname ss i) i (1+ i))
                (cond ((member e mine) nil)                ; already picked for this phase
                      ((member e used) (princ "\nThat path is already in another phase, so it was left out."))
                      (T (setq mine (cons e mine) used (cons e used) paths (cons (ms-ig-path e) paths))
                         (ms-ig-colour e)))))))
        (setq mine nil)
        (if (null paths)
          (setq go nil)                                     ; no paths: all the phases are done
          (progn
            (initget "Traffic Pedestrian")
            (setq kind (getkword (strcat "\nPhase " name " is [Traffic/Pedestrian] <Traffic>: ")))
            (if (null kind) (setq kind "Traffic"))
            (setq w 0.0)
            (if (= kind "Pedestrian")
              (progn
                (initget 6)
                (setq w (getreal (strcat "\nWidth of phase " name "'s crossing between the studs in metres <2.4>: ")))
                (if (null w) (setq w 2.4))))
            (setq phases (append phases (list (list name kind w paths))))
            (princ (strcat "\nPhase " name " (" (strcase kind T) "): " (itoa (length paths)) " path(s)."))))))
    ;; the next letter not yet used
    (setq def (ms-ig-next-letter name))
    (while (and (/= def "") (assoc def phases)) (setq def (ms-ig-next-letter def)))
    (if (= def "") (setq def "A")))
  ;; ---- every pair whose paths cross
  (if (< (length phases) 2)
    (princ "\nAt least two phases are needed.")
    (progn
      (if (vl-remove-if-not '(lambda (p) (= (cadr p) "Pedestrian")) phases)
        (progn
          (setq v (ms-num "WalkingSpeed" 1.2))
          (initget 6)
          (setq d (getreal (strcat "\nWalking speed in m/s (1.2, or 1.0 where there are many slower pedestrians) <"
                                   (rtos v 2 1) ">: ")))
          (if d (setq v d))))
      (ms-layer (ms-ig-layer) (ms-colour "IntergreenColour" 6))
      (setq *ms-ig-pts* nil)
      (foreach lp phases
        (foreach gp phases
          (if (and (/= (car lp) (car gp))
                   (not (and (= (cadr lp) "Pedestrian") (= (cadr gp) "Pedestrian"))))
            (progn
              ;; all the points where a path of lp crosses a path of gp, numbered
              (setq cr nil)
              (foreach a (cadddr lp) (foreach b (cadddr gp) (setq cr (append (ms-ig-cross a b) cr))))
              (if cr
                (progn
                  (setq x nil best nil s nil calc nil)
                  (cond
                    ((= (cadr lp) "Pedestrian")              ; pedestrian to traffic: the longest crossing
                     (setq len (apply 'max (mapcar 'ms-ig-length (cadddr lp))))
                     (setq d (+ (/ len v) 2.0) ig (if (equal d (fix d) 1e-6) (fix d) (1+ (fix d))))
                     (setq s (strcat (car lp) " to " (car gp) ": longest crossing " (ms-ig-f1 len) " m / "
                                     (rtos v 2 1) " m/s + 2 s = " (ms-ig-f1 d) " s, intergreen " (itoa ig) " s")
                           calc (list (strcat "      crosses phase " (car gp) " at " (ms-ig-numlist cr)))))
                    (T
                     ;; one line for each point (the worst, where paths cross more than once there)
                     (foreach c cr
                       (setq n (ms-ig-num (car c))
                             d (if (= (cadr gp) "Pedestrian")
                                 (+ (cadr c) (/ (caddr gp) 2.0))   ; to the furthest line of studs
                                 (- (cadr c) (caddr c))))          ; path difference
                       (if (or (null (assoc n calc)) (> d (cadr (assoc n calc))))
                         (setq calc (cons (list n d
                                                (if (= (cadr gp) "Pedestrian")
                                                  (strcat "      (" (itoa n) ") " (car lp) " " (ms-ig-f1 (cadr c))
                                                          " m + half the crossing " (ms-ig-f1 (/ (caddr gp) 2.0))
                                                          " m = " (ms-ig-f1 d) " m")
                                                  (strcat "      (" (itoa n) ") " (car lp) " " (ms-ig-f1 (cadr c))
                                                          " m - " (car gp) " " (ms-ig-f1 (caddr c)) " m = " (ms-ig-f1 d) " m")))
                                          (vl-remove-if '(lambda (r) (= (car r) n)) calc))))
                       (if (or (null x) (> d x)) (setq x d best n)))
                     (setq calc (mapcar 'caddr (vl-sort calc '(lambda (a b) (< (car a) (car b))))))
                     (setq ig (ms-ig-lookup x))
                     (setq s (strcat (car lp) " to " (car gp) ": x = " (ms-ig-f1 x) " m at (" (itoa best) "), intergreen "
                                     (if ig (itoa ig) "12+") " s" (if ig "" " (x over 73 m, beyond Table 6-1)")))))
                  (setq res (cons (cons s calc) res))))))))
      (setq res (reverse res))
      (if (null res)
        (princ "\nNo paths of different phases cross: no intergreens.")
        (progn
          (foreach r res (princ (strcat "\n  " (car r))) (foreach l (cdr r) (princ (strcat "\n  " l))))
          (setq pt (getpoint (strcat "\n" (itoa (length res)) " intergreens. Top left corner of the intergreen matrix: ")))
          (if pt
            (progn
              (setq pt (ms-2d pt))
              ;; replace the results of any earlier run, put the paths on the intergreen layer,
              ;; number the conflict points, then the matrix with the calculations under it
              (ms-ig-clear)
              (ms-ig-uncolour)                    ; their own colours back, on the intergreen layer
              (foreach e used
                (setq d (entget e))
                (entmod (subst (cons 8 (ms-ig-layer)) (assoc 8 d) d)))
              (setq placed T)
              (foreach c *ms-ig-pts* (ms-ig-point (cadr c) (car c) h))
              (setq mtx (length phases) i 0)
              (setq e (list (car pt) (- (cadr pt) (* (+ mtx 3) 2.2 h))))
              (ms-ig-text e "Intergreens (Traffic Signs Manual chapter 6, Table 6-1); (n) = conflict point" h)
              (foreach r res
                (foreach l r
                  (setq i (1+ i))
                  (ms-ig-text (list (car e) (- (cadr e) (* i 1.6 h))) l h)))
              (ms-ig-matrix pt))
            (princ "\nNothing placed.")))))))
  (if (not placed) (ms-ig-uncolour))     ; nothing placed: the paths as they were
  (oldback)
  (princ)
)

;; the results on the drawing: ((lose gain value-string) ...), the latest label of each pair winning
(defun ms-ig-results (/ ss i d s a b c lose gain v out k)
  (if (setq ss (ssget "_X" (list '(0 . "TEXT") (cons 8 (ms-ig-layer)))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)) s (cdr (assoc 1 d)) i (1+ i))
        (if (and (setq a (vl-string-search " to " s)) (setq b (vl-string-search ": " s))
                 (setq c (vl-string-search "intergreen " s)) (< a b c))
          (progn
            (setq lose (strcase (substr s 1 a)) gain (strcase (substr s (+ a 5) (- b a 4)))
                  v (substr s (+ c 12)))
            (setq v (substr v 1 (if (setq k (vl-string-search " " v)) k (strlen v))))
            (setq out (cons (list lose gain v) (vl-remove-if '(lambda (r) (and (= (car r) lose) (= (cadr r) gain))) out))))))))
  (reverse out))

;; the intergreen matrix as a table, top left at pt; returns the table or nil
(defun ms-ig-matrix (pt / res ph n h w e0 tbl rows r c v cells plain bold st oldts lay lcol)
  (setq res (ms-ig-results))
  (if (null res)
    (progn (princ "\nNo intergreens on the drawing yet: work them out with MSIntergreen first.") nil)
    (progn
      (foreach r res
        (if (not (member (car r) ph)) (setq ph (cons (car r) ph)))
        (if (not (member (cadr r) ph)) (setq ph (cons (cadr r) ph))))
      (setq ph (vl-sort ph '<) n (length ph))
      (setq h (ms-ig-height) w (* h 7.0))
      (ms-layer (ms-ig-matrix-layer) (ms-colour "IntergreenMatrixColour" 7))
      ;; one row for each phase losing right of way, one column for each gaining it
      (foreach r ph
        (setq cells (cons (cons r (mapcar '(lambda (c)
                                             (cond ((= r c) "-")
                                                   ((setq v (vl-remove-if-not '(lambda (x) (and (= (car x) r) (= (cadr x) c))) res))
                                                    (caddr (car v)))
                                                   (T "")))
                                           ph)) cells)))
      (setq cells (reverse cells) e0 (entlast))
      (setq plain (if (tblsearch "STYLE" "Mini_Signals_Arial") "Mini_Signals_Arial" "Standard")
            bold (if (tblsearch "STYLE" "Mini_Signals_Arial_Bold") "Mini_Signals_Arial_Bold" plain)
            st "Mini_Signals_Intergreen" oldts (getvar "ctablestyle"))
      (setq lay (ms-ig-matrix-layer) lcol (ms-colour "IntergreenMatrixColour" 7))
      (ms-run-script
        (append
          ;; the layer is made by the script too: in the CADCraft window the routine's
          ;; own layer change may not have happened yet when the script runs
          (if (tblsearch "LAYER" lay) nil
            (list (strcat "layer.new {\"name\":" (ms-json lay) ",\"color\":" (itoa lcol) "}")))
          (list
          (strcat "tablestyle {\"name\":" (ms-json st) ",\"textHeight\":" (ms-jnum (ms-tab-base))
                  ",\"margin\":" (ms-jnum (* 0.3 h)) ",\"current\":true}")
          (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Title\",\"textStyle\":"
                  (ms-json bold) ",\"textHeight\":" (ms-jnum (* 1.3 h)) (ms-tab-gap h) ",\"align\":\"MC\"}")
          (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Header\",\"textStyle\":"
                  (ms-json bold) ",\"textHeight\":" (ms-jnum h) (ms-tab-gap h) ",\"align\":\"MC\"}")
          (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":\"Data\",\"textStyle\":"
                  (ms-json plain) ",\"textHeight\":" (ms-jnum h) (ms-tab-gap h) ",\"align\":\"MC\"}"))
          (ms-tab-start pt w h (cons "From/To" ph) cells lay)))
      (setq tbl (ms-tab-done e0))
      (if tbl
        (progn                          ; the losing phases down the first column in bold, as the header
          (setq r 2 rows (list (strcat "properties.set {\"handles\":[" (ms-json (ms-ent-handle tbl))
                                       "],\"layer\":" (ms-json lay) ",\"color\":\"ByLayer\"}")
                                (ms-tab-title (ms-json (ms-ent-handle tbl)) (if *ms-tab-into* (cadddr *ms-tab-into*) "INTERGREEN MATRIX (s)"))))
          (repeat n
            (setq rows (cons (strcat "table.cellstyle {\"handle\":" (ms-json (ms-ent-handle tbl))
                                     ",\"style\":\"Header\",\"row\":" (itoa r) ",\"col\":0}") rows)
                  r (1+ r)))
          (ms-run-script rows)))
      (if oldts (vl-catch-all-apply 'setvar (list "ctablestyle" oldts)))
      (if tbl
        (progn (princ (strcat "\nIntergreen matrix: " (itoa n) " phases, " (itoa (length res)) " intergreens.")) tbl)
        (progn (princ "\nCADCraft did not make the table.") nil)))))

(defun c:MSIntergreenTable (/ pt)
  (oldstuff)
  (if (ms-ig-results)
    (progn
      (setvar "osmode" 0)
      (if (setq pt (getpoint "\nTop left corner of the intergreen matrix (it replaces the old one): "))
        (progn (ms-ig-erase-table) (ms-ig-matrix (ms-2d pt)))))
    (princ "\nNo intergreens on the drawing yet: work them out with MSIntergreen first."))
  (oldback)
  (princ)
)

;; ---------------------------------------------------------------------------
;; Signal visibility: an average car (4.4 x 1.8 m) with its front at the stop
;; line, and the driver's cone of vision from the driver's eye (right-hand
;; drive). TSM chapter 6, 3.1.6 and Figure 3-4: secondary heads should be in
;; the driver's line of sight, or within 30 degrees of it, and not more than
;; 50 m from the stop line. Car and cone are one block, to move or rotate.
(defun ms-vis-layer () (ms-getd "VisibilityLayer" "MS_Visibility"))
(defun ms-vis-pl (pts bul closed)
  (entmake (append (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 (ms-vis-layer))
                         '(100 . "AcDbPolyline") (cons 90 (length pts)) (cons 70 (if closed 1 0)))
                   (apply 'append (mapcar '(lambda (q b) (list (cons 10 (ms-2d q)) (cons 42 b))) pts bul))))
  (entlast))
(defun ms-vis-text (p s h rot just)
  (entmake (list '(0 . "TEXT") (cons 8 (ms-vis-layer)) (list 10 (car p) (cadr p) 0.0) (list 11 (car p) (cadr p) 0.0)
                 (cons 40 h) (cons 1 s) (cons 50 rot) (cons 7 (getvar "textstyle")) (cons 72 just) '(73 . 2)))
  (entlast))

(defun c:MSVisibility (/ sc P q a cA L h k rf rr ex ey eye R q1 q2 ents ins ss i e ip dx x y ang n out ab ad
                         loc b)
  (oldstuff)
  (setq sc (ms-scale)
        cA (ms-num "ConeAngle" 30.0)
        L (ms-num "ConeLength" 50.0)
        h (* 0.5 sc))
  (if (and (setq P (getpoint "\nFront of the car on the stop line (the middle of the lane): "))
           (setq q (getpoint P "\nDirection of travel: ")))
    (progn
      (setq P (ms-2d P) a (angle P (ms-2d q)))
      (if *MS-U64* (ms-u64-set "Visibility") (ms-layer (ms-vis-layer) (ms-colour "VisibilityColour" 3)))
      ;; local metres (x forward from the stop line, y to the left) to the drawing, unrotated:
      ;; the block is rotated as a whole afterwards
      (defun loc (x y) (list (+ (car P) (* x sc)) (+ (cadr P) (* y sc))))
      (setq rf 0.35 rr 0.25 b (/ (sin (/ pi 8)) (cos (/ pi 8))))   ; 90 degree corners
      ;; body
      (setq ents (list (ms-vis-pl (list (loc 0 (+ -0.9 rf)) (loc 0 (- 0.9 rf)) (loc (- rf) 0.9) (loc (+ -4.4 rr) 0.9)
                                        (loc -4.4 (- 0.9 rr)) (loc -4.4 (+ -0.9 rr)) (loc (+ -4.4 rr) -0.9) (loc (- rf) -0.9))
                                  (list 0 b 0 b 0 b 0 b) T)))
      ;; windscreen, roof, rear window and mirrors
      (setq ents (cons (ms-vis-pl (list (loc -1.25 -0.78) (loc -1.25 0.78)) '(0.12 0) nil) ents))
      (setq ents (cons (ms-vis-pl (list (loc -1.65 -0.72) (loc -1.65 0.72) (loc -3.55 0.72) (loc -3.55 -0.72)) '(0 0 0 0) T) ents))
      (setq ents (cons (ms-vis-pl (list (loc -3.9 -0.74) (loc -3.9 0.74)) '(-0.12 0) nil) ents))
      (foreach k '(1 -1)
        (setq ents (cons (ms-vis-pl (list (loc -1.45 (* k 0.9)) (loc -1.5 (* k 1.13)) (loc -1.68 (* k 1.13)) (loc -1.72 (* k 0.9)))
                                    '(0 0 0 0) nil) ents)))
      ;; the driver's eye: right-hand drive, behind the windscreen
      (setq ex -1.9 ey -0.4 eye (loc ex ey))
      (entmake (list '(0 . "CIRCLE") (cons 8 (ms-vis-layer)) (list 10 (car eye) (cadr eye) 0.0) (cons 40 (* 0.12 sc))))
      (setq ents (cons (entlast) ents))
      ;; the cone, reaching L beyond the stop line straight ahead
      (setq R (- L ex)
            q1 (loc (+ ex (* R (cos (degrad cA)))) (+ ey (* R (sin (degrad cA)))))
            q2 (loc (+ ex (* R (cos (degrad cA)))) (- ey (* R (sin (degrad cA))))))
      (setq ents (cons (ms-vis-pl (list eye q1 q2) (list 0 (- (/ (sin (degrad (/ cA 2.0))) (cos (degrad (/ cA 2.0))))) 0) T) ents))
      (setq ents (cons (ms-vis-pl (list eye (loc L ey)) '(0 0) nil) ents))       ; line of sight
      (setq ents (cons (ms-vis-text (loc (+ ex 9.0) (+ ey (* 9.0 (sin (degrad (/ cA 2.0)))))) (strcat (rtos cA 2 0) "%%d") h 0.0 1) ents))
      (setq ents (cons (ms-vis-text (loc (+ ex 9.0) (- ey (* 9.0 (sin (degrad (/ cA 2.0)))))) (strcat (rtos cA 2 0) "%%d") h 0.0 1) ents))
      (setq ents (cons (ms-vis-text (loc (* L 0.5) (+ ey (* 0.6 h (/ 1.0 sc)))) "Driver's line of sight" h 0.0 1) ents))
      (setq ents (cons (ms-vis-text (loc (+ L 1.0) ey) (strcat (rtos L 2 0) " m") h 0.0 0) ents))
      (setq ents (cons (ms-vis-text (loc (- -4.4 (* 1.2 h (/ 1.0 sc))) 0.0)
                                    (strcat "Secondary heads within " (rtos cA 2 0) "%%d of the line of sight, not more than "
                                            (rtos L 2 0) " m from the stop line (TSM chapter 6, 3.1.6)")
                                    (* 0.7 h) (* -0.5 pi) 1) ents))     ; behind the car, across it
      ;; one block, then turned to the direction of travel
      (setq ins (ms-combine (reverse ents) P 0.0))
      (setq ab (getvar "angbase") ad (getvar "angdir"))
      (ms-abs-angles)
      (if (/= a 0.0) (command "_.rotate" ins "" P (ms-deg a)))
      (setvar "angbase" ab) (setvar "angdir" ad)
      ;; the check: signal equipment ahead of the stop line, and whether it's in the cone
      (setq n 0 out nil)
      (if (setq ss (ssget "_X" (list '(0 . "INSERT") (cons 8 (ms-sig-layers)))))
        (progn (setq i 0)
          (repeat (sslength ss)
            (setq e (ssname ss i) i (1+ i)
                  ip (cdr (assoc 10 (entget e)))
                  dx (list (- (car ip) (car P)) (- (cadr ip) (cadr P)))
                  x (/ (+ (* (car dx) (cos a)) (* (cadr dx) (sin a))) sc)
                  y (/ (- (* (cadr dx) (cos a)) (* (car dx) (sin a))) sc))
            (if (and (> x 0.0) (< x (* 2.0 L)))
              (progn
                (setq ang (ms-deg (atan (- y ey) (- x ex))) n (1+ n))
                (setq out (cons (list x (strcat "\n  " (rtos x 2 1) " m beyond the stop line, "
                                                (rtos (abs ang) 2 0) " deg " (cond ((< (abs ang) 0.5) "ahead") ((> ang 0) "left") (T "right"))
                                                " of the line of sight: "
                                                (cond ((and (<= (abs ang) cA) (<= x L)) "in the cone")
                                                      ((> x L) (strcat "more than " (rtos L 2 0) " m away"))
                                                      ((and (>= x 1.5) (<= x 2.5)) "outside the cone (a primary 1.5 to 2.5 m beyond the stop line is fine)")
                                                      (T "outside the cone"))))
                                out)))))))
      (if out
        (progn (princ (strcat "\nSignal equipment ahead of this stop line (" (itoa n) "):"))
               (foreach o (vl-sort out '(lambda (u v) (< (car u) (car v)))) (princ (cadr o))))
        (princ "\nNo signal equipment found ahead of this stop line.")))
    (princ "\nNothing placed."))
  (oldback)
  (princ)
)

;;; ==========================================================================
;;;  Crossings: advanced stop lines, signal-controlled crossings, detection
;;;  zones, dropped kerbs and crossing dimensions.
;;;  Dimensions and limits are from the Traffic Signs Manual chapter 6 (TSM 6);
;;;  the paragraph or figure is given beside each.
;;; ==========================================================================

(defun c:Mllcs () (oldstuff) (ms-sig) (ms-insert "T_Signals" "Mllcs" T nil) (oldback))
;; diagram 3014, with the symbol from TSM 6, A.2
(defun c:Mwigwag () (oldstuff) (T_Signals) (ms-insert "T_Signals" "Mwigwag" T nil) (oldback))

;; the point x along direction a from o, and y to the left of it
(defun ms-cr-pt (o a x y) (polar (polar (ms-2d o) a x) (+ a (/ pi 2)) y))
;; how far p is to the left of the line through o in direction a
(defun ms-cr-off (o a p)
  (- (* (cos a) (- (cadr p) (cadr o))) (* (sin a) (- (car p) (car o)))))
(defun ms-cr-along (o a p)
  (+ (* (cos a) (- (car p) (car o))) (* (sin a) (- (cadr p) (cadr o)))))
;; a text angle that reads from the bottom or the right of the sheet
(defun ms-cr-read (a)
  (while (< a 0) (setq a (+ a (* 2 pi))))
  (while (>= a (* 2 pi)) (setq a (- a (* 2 pi))))
  (if (and (> a (+ (/ pi 2) 0.001)) (< a (+ (* 1.5 pi) 0.001))) (- a pi) a))
;; metres for a message, whatever the drawing units: 2.4 m, 3 m
(defun ms-cr-m (d / s)
  (setq s (rtos (/ d (ms-scale)) 2 2))
  (if (wcmatch s "*`.*")
    (while (wcmatch s "*0") (setq s (substr s 1 (1- (strlen s))))))
  (if (wcmatch s "*`.") (setq s (substr s 1 (1- (strlen s)))))
  (strcat s " m"))

;; ask for a distance in metres between lo and hi (nil = no limit). Enter takes
;; the default; a distance outside the limits is refused and asked again.
(defun ms-cr-ask (msg def lo hi why / v ok)
  (while (not ok)
    (initget 6)
    (setq v (getreal (strcat "\n" msg " in metres <" (ms-cr-m (* def (ms-scale))) ">: ")))
    (if (null v) (setq v def))
    (if (or (and lo (< v (- lo 1e-6))) (and hi (> v (+ hi 1e-6))))
      (princ (strcat "\nThat must be " (if lo (strcat "at least " (ms-cr-m (* lo (ms-scale)))) "")
                     (if (and lo hi) " and " "") (if hi (strcat "not more than " (ms-cr-m (* hi (ms-scale)))) "")
                     " (" why ")."))
      (setq ok T)))
  v)
;; a setting kept inside its limits, so it is always a valid default
(defun ms-cr-set (key def lo hi / v)
  (setq v (ms-num key def))
  (if (or (and lo (< v lo)) (and hi (> v hi))) def v))

;; a lining polyline: linetype nil = solid, w in metres
(defun ms-cr-line (pts lt w / e)
  (if lt (ms-load-ltype lt))
  (setvar "celtype" (if lt lt "Continuous"))
  (setq e (ms-pline pts (* w (ms-scale)) nil))
  (if lt (progn (ms-plinegen e) (command "_.chprop" e "" "_S" (ms-scale) "")))
  (setvar "celtype" "Continuous")
  e)
(defun ms-cr-text (p a h s)
  (entmake (list '(0 . "TEXT") (cons 8 (getvar "clayer")) (list 10 (car p) (cadr p) 0.0) (list 11 (car p) (cadr p) 0.0)
                 (cons 40 h) (cons 1 s) (cons 50 (ms-cr-read a)) (cons 7 (getvar "textstyle")) '(72 . 1) '(73 . 2)))
  (entlast))
(defun ms-cr-texth () (* (/ (ms-num "CrossingTextHeight" 300.0) 1000.0) (ms-scale)))

;; ---- advanced stop lines -------------------------------------------------
;; TSM 6, 12.14 and Figures 12-13 to 12-15 (diagrams 1001.2, 1001.2A, 1001.2B):
;; stop lines 4 to 7.5 m apart, 200 or 300 wide, cycle symbol 2750 high
;; (diagram 1057), and an approach lane (near side or central), a 45 degree
;; gate of 600 marks and 300 gaps, or neither. The points are picked on the
;; second (front) stop line; it is drawn with its middle on them.
;; The ASL is laid out across the approach (x, from the nearside kerb) and
;; along it (y, 0 at the front stop line, negative back towards the traffic).
;; With a kerb selected the lines along the approach follow it: x is measured
;; square to the kerb, y along it; otherwise the kerb is the straight line
;; square to the front stop line.
(defun ms-asl-base (y / c u q tg n)      ; kerb point and direction of travel at y
  (setq c (+ *asl-c0* (* *asl-s* y)) n (float (length *asl-segs*)))
  (cond ((< c 0.0) (setq tg (ms-lt-dirat *asl-segs* 0.0) q (polar (ms-lt-at *asl-segs* 0.0) tg c)))
        ((> c *asl-tot*) (setq tg (ms-lt-dirat *asl-segs* n) q (polar (ms-lt-at *asl-segs* n) tg (- c *asl-tot*))))
        (T (setq u (ms-al-param *asl-segs* c))
           (if (null u) (setq u n))
           (setq q (ms-lt-at *asl-segs* u) tg (ms-lt-dirat *asl-segs* u))))
  (list q (+ tg (if (< *asl-s* 0) pi 0.0))))
;; the direction across the approach (from the kerb into the road) at y
(defun ms-asl-a (y) (if *asl-segs* (- (cadr (ms-asl-base y)) (/ pi 2)) *asl-a*))
(defun ms-asl-p (x y / b)
  (if *asl-segs*
    (progn (setq b (ms-asl-base y)) (polar (car b) (- (cadr b) (/ pi 2)) x))
    (ms-cr-pt *asl-o* *asl-a* x y)))
;; the points of a line from (x0, y0) to (x1, y1): a curve along a curved kerb
(defun ms-asl-run (x0 y0 x1 y1 / n i f out)
  (setq n (if *asl-segs* (max 1 (fix (+ 0.5 (/ (abs (- y1 y0)) (* 0.5 (ms-scale)))))) 1) i 0)
  (repeat (1+ n)
    (setq f (/ i (float n)) out (cons (ms-asl-p (+ x0 (* f (- x1 x0))) (+ y0 (* f (- y1 y0)))) out) i (1+ i)))
  (reverse out))

(defun ms-asl-fill (x0 x1 y0 y1 / k e)     ; optional coloured surfacing
  (setq k (strcase (ms-asl-o "surfacing" (ms-getd "ASLSurfacing" "None"))))
  (if (wcmatch k "GREEN*,RED*")
    (progn
      (setq e (ms-cr-line (ms-asl-run (/ (+ x0 x1) 2.0) y0 (/ (+ x0 x1) 2.0) y1) nil (/ (- x1 x0) (ms-scale))))
      (command "_.chprop" e "" "_C" (if (wcmatch k "GREEN*") "96" "14") "")
      (command "_.draworder" e "" "_B"))))

;; the Advanced Stop Line window's choices (*MS-ASL-OPTS*), else nil: ask
(defun ms-asl-o (k d / v) (if (setq v (cdr (assoc k *ms-asl-o*))) v d))
(defun ms-asl-n (k / v) (if (setq v (cdr (assoc k *ms-asl-o*))) (if (numberp v) (float v) (atof v))))
;; a distance from the window, or asked for on the command line
(defun ms-asl-ask (key msg def lo hi why / v)
  (setq v (ms-asl-n key))
  (if (and v (or (null lo) (>= v (- lo 1e-6))) (or (null hi) (<= v (+ hi 1e-6))))
    v
    (ms-cr-ask msg def lo hi why)))

(defun c:MSASL (/ sc k p1 p2 a b wide dep sw lw ll bd c x0 x1 cl lt es kerb z pr q tg h)
  (oldstuff) (ms-kerb-snaps)
  (setq *ms-asl-o* *MS-ASL-OPTS* *MS-ASL-OPTS* nil *asl-segs* nil)
  (T_Lines) (ms-abs-angles)
  (setq sc (ms-scale)
        sw (if (= (atoi (ms-asl-o "stopline" (ms-getd "ASLStopLine" "200"))) 300) 0.3 0.2)
        cl 0.1)
  (setq k (ms-asl-o "approach" nil))
  (if (not (member k '("Lane" "Central" "Gate" "None")))
    (progn
      (initget "Lane Central Gate None")
      (setq k (getkword "\nApproach: nearside cycle Lane, Central cycle lane, Gate or None [Lane/Central/Gate/None] <Lane>: "))
      (if (null k) (setq k "Lane"))))
  ;; the nearside kerb to follow (a line or a polyline, curved or straight), or none
  (setq z T)
  (while z
    (setq es (entsel "\nSelect the nearside kerb to follow, or <Enter> for a straight kerb: "))
    (cond ((null es) (setq z nil))
          ((member (cdr (assoc 0 (entget (car es)))) '("LWPOLYLINE" "LINE")) (setq kerb (car es) z nil))
          (T (princ "\nThe kerb must be a polyline or a line."))))
  (setq p1 (getpoint "\nFront stop line, at the nearside kerb: "))
  (if p1 (setq p2 (getpoint p1 "\nFront stop line, at the centre line (or offside edge): ")))
  (if p2
    (progn
      (setq p1 (ms-2d p1) p2 (ms-2d p2))
      (if kerb
        (progn
          ;; the front stop line starts on the kerb, square to it; the approach is as
          ;; wide as the centre line point is from the kerb; traffic has the kerb on its left
          (setq *asl-segs* (ms-al-segs kerb) *asl-tot* (ms-al-chain *asl-segs* (float (length *asl-segs*)))
                pr (ms-lt-param *asl-segs* p1)
                *asl-c0* (ms-al-chain *asl-segs* (car pr))
                q (ms-lt-at *asl-segs* (car pr)) tg (ms-lt-dirat *asl-segs* (car pr))
                wide (cadr (ms-lt-param *asl-segs* p2))
                a (if (> (ms-cr-off q tg p2) 0) (+ tg (/ pi 2)) (- tg (/ pi 2)))
                h (+ a (/ pi 2))
                *asl-s* (if (> (cos (- h tg)) 0) 1.0 -1.0)
                p1 q))
        (setq a (angle p1 p2) wide (distance p1 p2)))
      (setq *asl-o* p1 *asl-a* a)
      (setq dep (* sc (ms-asl-ask "depth" "Distance between the two stop lines" (ms-cr-set "ASLDepth" 5.0 4.0 7.5) 4.0 7.5 "TSM 6, 12.14.5")))
      (cond
        ((= k "Lane")
         (setq lw (* sc (ms-asl-ask "width" "Width of the cycle lane" (ms-num "ASLLaneWidth" 1.5) 1.0 nil "1.5 m or more is preferred, TSM 6, 12.14.2"))
               x0 0.0 x1 lw)
         (setq bd (ms-asl-o "lanetype" nil))
         (if (not (member bd '("Advisory" "Mandatory")))
           (progn (initget "Advisory Mandatory")
                  (setq bd (getkword "\nCycle lane [Advisory/Mandatory] <Advisory>: ")))))
        ((= k "Central")
         (setq lw (* sc (ms-asl-ask "centralwidth" "Width of the central cycle lane" 2.0 2.0 nil "TSM 6, 12.14.6")))
         (setq c (getpoint "\nMiddle of the central cycle lane <middle of the approach>: "))
         (setq c (cond ((null c) (/ wide 2.0))
                       (*asl-segs* (cadr (ms-lt-param *asl-segs* (ms-2d c))))
                       (T (ms-cr-along p1 a c))))
         (setq x0 (- c (/ lw 2.0)) x1 (+ c (/ lw 2.0)) bd "Advisory"))
        ((= k "Gate")
         (setq lw (* sc (ms-asl-ask "width" "Width of the gate" (ms-num "ASLLaneWidth" 1.5) 1.0 nil "1.5 m or more is preferred"))
               x0 0.0 x1 lw)))
      (if (member k '("Lane" "Central"))
        (setq ll (* sc (ms-asl-ask "length" "Length of the cycle lane" (ms-num "ASLLaneLength" 10.0) 1.0 nil "behind the first stop line"))))
      (cond
        ((and x1 (or (< x0 -1e-6) (> x1 (- wide (* 0.5 sc)))))
         (princ (strcat "\nA " (ms-cr-m lw) " cycle lane does not fit there: the approach is " (ms-cr-m wide) " wide.")))
        (T
         (setvar "osmode" 0)
         (if (member k '("Lane" "Central")) (ms-asl-fill x0 x1 (- 0.0 dep ll) (- dep)))
         (ms-asl-fill 0.0 wide (- dep) 0.0)
         ;; the two stop lines, and the line along the centre of the road
         (ms-cr-line (ms-asl-run 0.0 0.0 wide 0.0) nil sw)
         (if (and x0 (> x0 1e-6)) (ms-cr-line (ms-asl-run 0.0 (- dep) x0 (- dep)) nil sw))
         (ms-cr-line (ms-asl-run (if x1 x1 0.0) (- dep) wide (- dep)) nil sw)
         (if (/= (strcase (ms-asl-o "centreline" (ms-getd "ASLCentreLine" "Yes"))) "NO")
           (ms-cr-line (ms-asl-run (- wide (* 0.5 cl sc)) 0.0 (- wide (* 0.5 cl sc)) (- dep)) nil cl))
         ;; the cycle lane: diagram 1004 (advisory) or 1049B (mandatory)
         (setq lt (if (= bd "Mandatory") nil "4-2"))
         (if ll
           (progn
             (if (> x0 1e-6) (ms-cr-line (ms-asl-run x0 (- dep) x0 (- 0.0 dep ll)) lt 0.15))
             (ms-cr-line (ms-asl-run x1 (- dep) x1 (- 0.0 dep ll)) lt 0.15)
             (if (> ll (* 3.0 sc))
               (ms-insert-at "T_Lines" "Mbike" "1780" (ms-asl-p (/ (+ x0 x1) 2.0) (- 0.0 dep (* 2.6 sc))) sc
                             (ms-deg (ms-asl-a (- 0.0 dep (* 2.6 sc)))) nil))))
         ;; the gate: back from the end of the stop line to the kerb at 45 degrees
         (if (= k "Gate")
           (ms-cr-line (ms-asl-run x1 (- dep) 0.0 (- 0.0 dep x1)) "600-300" 0.15))
         ;; the cycle symbol in the middle of the waiting area
         (setq b (- (* -0.5 dep) (* 1.375 sc)))
         (ms-insert-at "T_Lines" "Mbike" "2750" (ms-asl-p (/ wide 2.0) b) sc (ms-deg (ms-asl-a b)) nil)
         (princ (strcat "\nAdvanced stop line: stop lines " (ms-cr-m dep) " apart"
                        (cond ((= k "Lane") (strcat ", " (strcase (if bd bd "Advisory") T) " nearside cycle lane " (ms-cr-m lw) " wide"))
                              ((= k "Central") (strcat ", advisory central cycle lane " (ms-cr-m lw) " wide"))
                              ((= k "Gate") (strcat ", gate " (ms-cr-m lw) " wide"))
                              (T ", no approach lane or gate (diagram 1001.2B)"))
                        (if *asl-segs* ", following the kerb" "")
                        "."))
         (if (and (member k '("Lane" "Gate")) (< lw (* 1.499 sc)))
           (princ "\nNote: a cycle lane at least 1.5 m wide is preferred (TSM 6, 12.14.2)."))))))
  (setq *asl-segs* nil)
  (oldback))

;; ---- crossing dimensions -------------------------------------------------
;; a real dimension from q1 to q2 with its line through q3, sized to suit
(defun ms-cr-dim (q1 q2 q3 / old h vars)
  (setq h (* (/ (ms-num "DimensionTextHeight" 300.0) 1000.0) (ms-scale)) vars '("dimscale" "dimtxt" "dimasz" "dimexo" "dimexe" "dimgap" "dimdec" "dimzin"))
  (ms-layer (ms-getd "DimensionLayer" "MS_Dimensions") (ms-colour "DimensionColour" 7))
  (setq old (mapcar 'getvar vars))
  (mapcar 'setvar vars (list 1.0 h (* 0.8 h) (* 0.4 h) (* 0.5 h) (* 0.35 h) (if (< (ms-scale) 10) 2 0) 0))
  (command "_.dimaligned" (ms-2d q1) (ms-2d q2) (ms-2d q3))
  (mapcar 'setvar vars old)
  (entlast))

;; (name minimum maximum recommended reference), in metres
(setq *ms-cr-limits*
  '(("Pedestrian" 2.4 10.0 nil "TSM 6, 15.7.5 and 19.1.1")
    ("Toucan" 3.0 10.0 4.0 "TSM 6, 20.1.5")
    ("Zebra" 2.4 10.0 nil "TSM 6, 16.2.1 and 16.2.8")
    ("Equestrian" 2.4 10.0 nil "TSM 6, Figure 22-1")
    ("Gap" 3.0 5.0 nil "between the two parts, TSM 6, 22.5.2")))
(defun ms-cr-check (kind d / r m)
  (if (setq r (assoc kind *ms-cr-limits*))
    (progn
      (setq m (/ d (ms-scale)))
      (princ (strcat "\n" (if (= kind "Gap") "Gap between crossings" (strcat kind " crossing")) " " (ms-cr-m d) ": "
                     (cond ((< m (- (cadr r) 0.001)) (strcat "TOO NARROW, the minimum is " (ms-cr-m (* (cadr r) (ms-scale)))))
                           ((> m (+ (caddr r) 0.001)) (strcat "TOO WIDE, the maximum is " (ms-cr-m (* (caddr r) (ms-scale)))))
                           ((and (cadddr r) (< m (- (cadddr r) 0.001)))
                            (strcat "allowed, but " (ms-cr-m (* (cadddr r) (ms-scale))) " is recommended"))
                           (T "OK"))
                     " (" (nth 4 r) ").")))))

(defun c:MSCrossingDim (/ k q1 q2 q3)
  (oldstuff) (ms-kerb-snaps) (ms-textstyle)
  (initget "Pedestrian Toucan Equestrian Gap None")
  (setq k (getkword "\nWidth of a Pedestrian, Toucan or Equestrian crossing, the Gap between two, or None (no check) [Pedestrian/Toucan/Equestrian/Gap/None] <Pedestrian>: "))
  (if (null k) (setq k "Pedestrian"))
  (setq q1 (getpoint "\nFirst edge of the crossing: "))
  (if q1 (setq q2 (getpoint q1 "\nOther edge of the crossing: ")))
  (if q2 (setq q3 (getpoint q2 "\nPosition of the dimension line: ")))
  (if q3
    (progn (setvar "osmode" 0)
           (ms-cr-dim q1 q2 q3)
           (ms-cr-check k (distance (ms-2d q1) (ms-2d q2)))))
  (oldback))

;; ---- signal-controlled crossings -----------------------------------------
;; Rows of studs (diagram 1055.1, or 1055.2 for an equestrian crossing beside a
;; pedestrian or Toucan one), the stop lines (diagram 1001) and the widths.
;; TSM 6, 15.9.2 (studs), 18.1.5 (stop lines) and Figure 22-1.
(defun ms-cr-width (kind def / r)
  (setq r (assoc kind *ms-cr-limits*))
  (* (ms-scale) (ms-cr-ask (if (= kind "Gap") "Gap between the two crossings" (strcat "Width of the " (strcase kind T) " crossing"))
                           def (cadr r) (caddr r) (nth 4 r))))

;; The ribbon's crossing window sets *MS-CR-OPTS* to an association list of
;; the answers; each one given is not asked. A width outside its limits is asked.
(defun ms-cro (key) (cdr (assoc key *ms-cr-o*)))
(defun ms-cr-width-o (key kind def / v r)
  (setq v (ms-cro key) r (assoc kind *ms-cr-limits*))
  (if (and (numberp v) (>= v (- (cadr r) 1e-6)) (<= v (+ (caddr r) 1e-6)))
    (* (ms-scale) v)
    (ms-cr-width kind def)))
;; stop lines to the studs, metres
(defun ms-cr-ds (/ v)
  (setq v (ms-cro "ds"))
  (if (and (numberp v) (>= v 1.7) (<= v 10.0)) v
    (ms-cr-ask "Stop lines to the studs" 3.0 1.7 10.0 "normally 3 m, TSM 6, 18.1.5")))

;; ---- the crossing frame: straight kerbs, or kerbs to follow ---------------
;; A crossing is laid out from p1 (*cf-o*) towards p2, in the direction *cf-a*,
;; with y to the left. Line 1 is the kerb at p1, line 2 the kerb at p2 and line 0
;; the centre line of the road. With no kerbs selected all three are straight and
;; square to the crossing. With kerbs selected (*cf-k1*, *cf-k2*, *cf-kc*: points
;; and distances, as *ms-kz*) the studs and stop lines stay straight and parallel
;; and end on the kerbs; the zig-zags, dropped kerbs and paving run along them.
(setq *cf-reach* 80.0)                   ; metres of kerb used each way

(defun ms-cf-pick (msg / es pts z ty)
  (setq z T)
  (while z
    (setq es (entsel msg))
    (cond
      ((null es) (setq z nil))
      ((member (setq ty (cdr (assoc 0 (entget (car es))))) '("LINE" "ARC" "CIRCLE" "LWPOLYLINE" "SPLINE"))
       (setq pts (ms-kz-points (car es)) z nil))
      (T (princ "\nThe kerb must be a line, arc, circle, polyline or spline."))))
  pts)
;; the kerbs to follow: (points points), the second nil when it is parallel to
;; the first; nil for straight kerbs
(defun ms-cf-ask (/ k1)
  (if (setq k1 (ms-cf-pick "\nSelect the kerb at one side to follow, or <Enter> for straight kerbs: "))
    (list k1 (ms-cf-pick "\nSelect the kerb at the other side, or <Enter> if it is parallel to the first: "))))

;; The kerb within reach of p, carried on straight past its ends: (points
;; distances first last), first and last being the ends of the real kerb.
(defun ms-cf-near (pts p / r tot s q out s1 s2 e1 e2 l)
  (setq r (* *cf-reach* (ms-scale)))
  (foreach q pts (if (or (null out) (> (distance q (car out)) 1e-9)) (setq out (cons q out))))
  (setq pts (reverse out))
  (ms-kz-set pts)
  (setq s (ms-kz-station p) tot (last (cadr *ms-kz*)))
  (if (and (cddr pts) (< (distance (car pts) (last pts)) 1e-6))
    (progn                                ; closed: join it away from the crossing
      (if (< s (/ tot 2.0)) (setq s (+ s tot)))
      (setq pts (append pts (cdr pts)) r (min r (* 0.49 tot)) tot (* 2.0 tot))))
  (setq s1 (max 0.0 (- s r)) s2 (min tot (+ s r))
        out (ms-sub-pts pts s1 s2) l (- s2 s1) e1 0.0)
  (if (> (- r (- s s1)) 1e-6)             ; it ends within reach
    (setq e1 (- r (- s s1)) out (cons (polar (car out) (angle (cadr out) (car out)) e1) out)))
  (if (> (- r (- s2 s)) 1e-6)
    (setq e2 (- r (- s2 s)) out (reverse out)
          out (reverse (cons (polar (car out) (angle (cadr out) (car out)) e2) out))))
  (ms-kz-set out)
  (append *ms-kz* (list e1 (+ e1 l))))
;; how far p is from the points of a kerb
(defun ms-cf-dist (pts p) (ms-kz-set pts) (distance p (car (ms-kz-at (ms-kz-station p)))))

;; a line parallel to the kerb k from its point o, out from it on the side of p: at the distance d,
;; or with the points of the other kerb pts at the fraction d of the way to it
(defun ms-cf-offset (k o p d pts reach / sc s0 side st half q w h last0 i)
  (setq sc (ms-scale) *ms-kz* k s0 (ms-kz-station o) q (ms-kz-at s0)
        side (if (< (ms-cr-off (car q) (cadr q) p) 0) -1.0 1.0))
  (foreach dir '(-1.0 1.0)
    (setq i (if (< dir 0) 0 1) half nil last0 *cf-w*)
    (while (<= (* i sc) (* reach 1.0001))
      (setq q (ms-kz-at (+ s0 (* dir i sc))) h (+ (cadr q) (* side (/ pi 2))) w d)
      (if pts
        (progn
          ;; where the road widens into a junction the last width is kept
          (setq st (ms-ray-hit (car q) h pts) w (if st (distance (car q) st) 0.0))
          (if (< (* 0.75 last0) w (* 1.3 last0)) (setq last0 w) (setq w last0))
          (setq w (* d w))))
      (setq half (cons (polar (car q) h w) half) i (1+ i)))
    (if (< dir 0) (setq *cf-half* half) (setq half (append *cf-half* (reverse half)))))
  half)

;; start a crossing from p1 to p2: returns the two points, moved onto the kerbs
(defun ms-cf-start (ks p1 p2 / a b q)
  (setq *cf-k1* nil *cf-k2* nil *cf-kc* nil *cf-short* nil)
  (if ks
    (progn
      (setq a (car ks) b (cadr ks))
      ;; the kerbs may have been selected the other way round from the points
      (if b
        (if (> (+ (ms-cf-dist a p1) (ms-cf-dist b p2)) (+ (ms-cf-dist a p2) (ms-cf-dist b p1)))
          (setq q a a b b q))
        (if (> (ms-cf-dist a p1) (ms-cf-dist a p2)) (setq b a a nil)))
      (if a (setq *cf-k1* (ms-cf-near a p1)))
      (if b (setq *cf-k2* (ms-cf-near b p2)))
      (setq *cf-w* (distance p1 p2))
      (if (null b) (setq *cf-k2* (ms-cf-near (ms-cf-offset *cf-k1* p1 p2 (ms-cf-dist (car *cf-k1*) p2) nil (* *cf-reach* (ms-scale))) p2)))
      (if (null a) (setq *cf-k1* (ms-cf-near (ms-cf-offset *cf-k2* p2 p1 (ms-cf-dist (car *cf-k2*) p1) nil (* *cf-reach* (ms-scale))) p1)))
      (setq *ms-kz* *cf-k1* p1 (car (ms-kz-at (ms-kz-station p1)))
            *ms-kz* *cf-k2* p2 (car (ms-kz-at (ms-kz-station p2))))))
  (setq *cf-o* p1 *cf-a* (angle p1 p2) *cf-l* (distance p1 p2) *cf-m* nil)
  (list p1 p2))
;; the centre line of the road, m across from p1 (nil: none)
(defun ms-cf-mid (m / q)
  (setq *cf-m* m)
  (if (and m *cf-k1*)
    (progn
      (setq *ms-kz* *cf-k1* q (ms-kz-at (ms-kz-station *cf-o*))
            *cf-w* (* *cf-l* (abs (sin (- *cf-a* (cadr q)))))      ; square to the kerb
            q (ms-cf-offset *cf-k1* *cf-o* (ms-cr-pt *cf-o* *cf-a* *cf-l* 0.0) (/ m *cf-l*) (car *cf-k2*) (* 75.0 (ms-scale))))
      (ms-kz-set q)
      (setq *cf-kc* (append *ms-kz* (list -1e99 1e99))))))
(defun ms-cf-line (i) (cond ((= i 1) *cf-k1*) ((= i 2) *cf-k2*) (T *cf-kc*)))
;; where the line across the road at y meets line i
(defun ms-cf-pt (i y / k e f1 f2 p q best)
  (setq e (ms-cr-pt *cf-o* *cf-a* (cond ((= i 1) 0.0) ((= i 2) *cf-l*) (T *cf-m*)) y))
  (if (setq k (ms-cf-line i))
    (progn
      (setq f1 (polar e *cf-a* (* 2.0 *cf-l*)) f2 (polar e *cf-a* (* -2.0 *cf-l*)) p (car k))
      (while (cdr p)
        (if (setq q (inters f1 f2 (car p) (cadr p) T))
          (if (or (null best) (< (distance q e) (distance best e))) (setq best (ms-2d q))))
        (setq p (cdr p)))
      (if best (setq e best))))
  e)
;; how far across the road the kerb at p2 reaches along the crossing
(defun ms-cf-far (rows sgn)
  (if *cf-k2*
    (apply 'max (mapcar '(lambda (y) (ms-cr-along *cf-o* *cf-a* (ms-cf-pt 2 (* sgn y)))) rows))
    *cf-l*))
;; a zebra stripe at the fraction f across the road, from the edge to y
(defun ms-cf-stripe (f y / i out p q)
  (if *cf-k1*
    (progn (setq i 0)
           (while (<= i 8)
             (setq p (ms-cf-pt 1 (* y (/ i 8.0))) q (ms-cf-pt 2 (* y (/ i 8.0)))
                   out (cons (polar p (angle p q) (* f (distance p q))) out) i (1+ i)))
           (reverse out))
    (list (ms-cr-pt *cf-o* *cf-a* (* f *cf-l*) 0.0) (ms-cr-pt *cf-o* *cf-a* (* f *cf-l*) y))))

;; ms-kz-pt works along line i from the crossing's y, dir 1 up or -1 down, with x
;; into the road (on the centre line: towards p2)
(defun ms-cf-along (i y dir / s k r)
  (setq *ms-kz* (ms-cf-line i) s (ms-kz-station (ms-cf-pt i y)) k (ms-kz-at s) r (cadr k)
        dir (if (> (* dir (sin (- r *cf-a*))) 0) 1.0 -1.0))
  (if (< dir 0) (setq r (+ r pi)))
  (setq *ms-kz-f* (list s dir (if (> (* (if (= i 2) -1.0 1.0) (sin (- *cf-a* r))) 0) 1.0 -1.0))))
;; the points along it at x from y0 to y1
(defun ms-cf-run (x y0 y1 / n i out)
  (setq n (max 1 (fix (+ 0.5 (/ (abs (- y1 y0)) (* 0.5 (ms-scale)))))) i 0)
  (repeat (1+ n) (setq out (cons (ms-kz-pt x (+ y0 (* (/ i (float n)) (- y1 y0)))) out) i (1+ i)))
  (reverse out))

;; One line of zig-zags and its far terminal line along line i, n marks from the
;; stop line lw wide at y; term T: a terminal line there instead.
(defun ms-cf-zigs (i y dir n lw term / sc a x xs zo mlen ye s)
  (setq sc (ms-scale) a *cf-a* mlen (* sc (+ (* n 2.129) 0.15))
        zo (if (= i 0) (* -0.25 sc) (* sc (/ (ms-cr-set "ZigZagOffset" 200.0 0.0 2000.0) 1000.0))))
  (if (ms-cf-line i)
    (progn
      (ms-cf-along i y dir)
      (setq x (if (= i 0) (* -0.3 sc) zo) ye (* 0.5 lw sc) s 0)
      (if term (ms-kz-line x 0.0 (+ x (* 0.6 sc)) 0.0 0.2))
      (while (< s n)
        (ms-kz-line (+ zo (* sc (if (= (rem s 2) 0) 0.05 0.45))) (+ ye (* sc (+ 0.16 (* s 2.129))))
                    (+ zo (* sc (if (= (rem s 2) 0) 0.45 0.05))) (+ ye (* sc (+ 0.16 (* s 2.129) 1.959))) 0.1)
        (setq s (1+ s)))
      (setq ye (+ ye mlen (* 0.1 sc)))
      (ms-kz-line x ye (+ x (* 0.6 sc)) ye 0.2)
      (setq s (+ (car *ms-kz-f*) (* (cadr *ms-kz-f*) ye)))
      (if (or (< s (- (caddr *ms-kz*) (* 0.01 sc))) (> s (+ (cadddr *ms-kz*) (* 0.01 sc)))) (setq *cf-short* T)))
    (progn
      (setq xs (if (= i 2) -1.0 1.0) x (cond ((= i 1) 0.0) ((= i 2) *cf-l*) (T *cf-m*)) ye (+ y (* dir 0.5 lw sc)))
      (if term (ms-fc-term *cf-o* a (+ x (* xs zo)) xs y))
      (ms-fc-zig *cf-o* a (+ x (* xs zo)) xs ye dir n)
      (ms-fc-term *cf-o* a (+ x (if (= i 0) (* -0.3 sc) (* xs zo))) xs (+ ye (* dir (+ mlen (* 0.1 sc))))))))

;; the dropped kerb at kerb i, from y0 to y1; run = length of the footway ramp
(defun ms-cf-kerb (i y0 y1 run / sc kw tr l b)
  (if (null (ms-cf-line i))
    (ms-fc-kerb *cf-o* *cf-a* (if (= i 1) 0.0 *cf-l*) (if (= i 1) -1.0 1.0) y0 y1 run)
    (progn
      (setq sc (ms-scale) kw (* 0.125 sc) tr (* sc (/ (ms-num "KerbDropperLength" 915.0) 1000.0)))
      (ms-layer (ms-getd "DroppedKerbLayer" "MS_DroppedKerb") (ms-colour "DroppedKerbColour" 30))
      (ms-cf-along i y0 1.0)
      (setq l (abs (- (ms-kz-station (ms-cf-pt i y1)) (car *ms-kz-f*))) b (- 0.0 kw run))
      (ms-cr-line (append (ms-cf-run 0.0 0.0 l) (ms-cf-run (- kw) l 0.0) (list (ms-kz-pt 0.0 0.0))) nil 0.0)
      (foreach e (list (list 0.0 (- tr)) (list l (+ l tr)))
        (ms-cr-line (append (ms-cf-run 0.0 (car e) (cadr e)) (ms-cf-run (- kw) (cadr e) (car e))
                            (list (ms-kz-pt 0.0 (cadr e)))) nil 0.0))
      (if (> run kw)
        (progn
          (ms-cr-line (append (list (ms-kz-pt (- kw) (- tr))) (ms-cf-run b 0.0 l) (list (ms-kz-pt (- kw) (+ l tr)))) nil 0.0)
          (foreach y (list 0.0 l) (ms-cr-line (list (ms-kz-pt (- kw) y) (ms-kz-pt b y)) nil 0.0)))))))

;; blister paving behind the dropped kerb at kerb i, from lo to hi. The rows follow
;; the kerb; the stem of the L is straight, square to it.
(defun ms-cf-tactile (i lo hi kind rear / sc kw a l size rows b y y1 x d td q)
  (setq sc (ms-scale) kw (* 0.125 sc) a *cf-a*)
  (if (null (ms-cf-line i))
    (if (= i 1)
      (ms-fc-tactile (ms-cr-pt *cf-o* a (- kw) lo) (+ a (/ pi 2)) (- hi lo) kind rear)
      (ms-fc-tactile (ms-cr-pt *cf-o* a (+ *cf-l* kw) hi) (- a (/ pi 2)) (- hi lo) kind rear))
    (progn
      (setq size (* (/ (ms-num "TactileSize" 400.0) 1000.0) sc) rows (if (= kind "Three-rows") 3 2) b 0)
      (ms-tactile-setup)
      (if (= i 1) (ms-cf-along 1 lo 1.0) (ms-cf-along 2 hi -1.0))
      (setq l (abs (- (ms-kz-station (ms-cf-pt i (if (= i 1) hi lo))) (car *ms-kz-f*))))
      (while (< b rows)
        (setq y 0.0 x (- 0.0 kw (* b size)))
        (while (> (- l y) (if (> y 0) (* 0.05 sc) 0.0))
          (setq y1 (min l (+ y size)))
          (ms-pline (list (ms-kz-pt x y) (ms-kz-pt x y1) (ms-kz-pt (- x size) y1) (ms-kz-pt (- x size) y)) 0.0 T)
          (setq y y1))
        (setq b (1+ b)))
      (if (= kind "L-shape")
        (progn
          (setq d (* 2 size) q (ms-kz-pt (- 0.0 kw d) (* 1.5 size))
                b (angle (ms-kz-pt 0.0 (* 1.5 size)) q)        ; back from the kerb
                q (polar q (+ b (/ pi 2)) (* 1.5 size)))
          (while (> (setq td (min size (- rear d))) (* 0.05 sc))
            (setq x q)
            (repeat 3 (ms-square x (- b (/ pi 2)) td size) (setq x (polar x (- b (/ pi 2)) size)))
            (setq d (+ d size) q (polar q b size))))))))

(defun ms-cf-report ()
  (if *cf-k1*
    (progn
      (princ "\nThe markings follow the kerbs: the marks are 2 m long along each line, so on a bend the lines do not end level.")
      (if *cf-short* (princ "\nA kerb line ends before the zig-zags do: they carry on straight from its end.")))))

(defun c:MSCrossing (/ ks off sc k k2 p1 p2 p3 a len sgn rows tot w1 gap w2 sl ds mid y dm side lh)
  (oldstuff) (ms-kerb-snaps)
  (T_Lines) (ms-textstyle)
  (setq *ms-cr-o* *MS-CR-OPTS* *MS-CR-OPTS* nil)
  (setq sc (ms-scale))
  (setq k (cond ((ms-cro "kind")) (T (initget "Pedestrian Toucan Equestrian Parallel") (getkword "\nCrossing: Pedestrian (Puffin), Toucan, Equestrian, or Parallel equestrian and other (Pegasus) [Pedestrian/Toucan/Equestrian/Parallel] <Pedestrian>: "))))
  (if (null k) (setq k "Pedestrian"))
  (if (= k "Parallel")
    (progn (setq k2 (cond ((ms-cro "k2")) (T (initget "Toucan Pedestrian") (getkword "\nThe crossing beside the equestrian one [Toucan/Pedestrian] <Toucan>: "))))
           (if (null k2) (setq k2 "Toucan"))))
  (setq ks (ms-cf-ask))
  (setq p1 (getpoint (strcat "\nEdge of the " (strcase (if k2 k2 k) T) " crossing, at one kerb: ")))
  (if p1 (setq p2 (getpoint p1 "\nThe same edge, at the other kerb: ")))
  (if p2 (setq p3 (getpoint (if k2 "\nSide of that edge the crossings are on: " "\nSide of that edge the crossing is on: "))))
  (cond
    ((null p3))
    ((< (distance (ms-2d p1) (ms-2d p2)) (* 2.0 sc)) (princ "\nThe two kerbs are less than 2 m apart."))
    (T
     (setq p1 (ms-cf-start ks (ms-2d p1) (ms-2d p2)) p2 (cadr p1) p1 (car p1) a (angle p1 p2) len (distance p1 p2)
           sgn (if (< (ms-cr-off p1 a p3) 0) -1.0 1.0))
     (setq w1 (ms-cr-width-o "w1" (if k2 k2 k) (cond ((= (if k2 k2 k) "Toucan") 4.0) ((= k "Equestrian") 3.0) (T 2.4))))
     (setq rows (list 0.0 w1) tot w1)
     (if k2
       (setq gap (ms-cr-width-o "gap" "Gap" 3.0) w2 (ms-cr-width-o "w2" "Equestrian" 3.0)
             tot (+ w1 gap w2) rows (list 0.0 w1 (+ w1 gap) tot)))
     (setq sl (cond ((ms-cro "sl")) (T (initget "Two-way One-way None") (getkword "\nStop lines: Two-way road, One-way road or None [Two-way/One-way/None] <Two-way>: "))))
     (if (null sl) (setq sl "Two-way"))
     (if (/= sl "None")
       (setq ds (* sc (ms-cr-ds))))
     (cond
       ((= sl "Two-way")
        (setq mid (getpoint "\nCentre line of the road <half way between the kerbs>: "))
        (setq mid (if mid (ms-cr-along p1 a mid) (/ len 2.0)))
        (if (or (<= mid 0) (>= mid len)) (setq mid (/ len 2.0))))
       ((= sl "One-way")
        (while (null side) (setq side (getpoint "\nPick a point on the approach, before the crossing: ")))
        (setq side (* sgn (ms-cr-off p1 a side)))))
     (setq dm (cond ((ms-cro "dm")) (T (initget "Yes No") (getkword "\nDimension the crossing widths [Yes/No] <Yes>: "))))
     (ms-cf-mid mid)
     (setvar "osmode" 0)
     ;; the studs: 100 mm square, 600 mm apart
     (ms-load-ltype "studs")
     (setvar "celtype" "studs")
     (foreach y rows (ms-studs (ms-cf-pt 1 (* sgn y)) (ms-cf-pt 2 (* sgn y)) sc))
     (setvar "celtype" "Continuous")
     ;; traffic keeps left: on the approach at the left of the line p1-p2 it
     ;; heads back towards the line, so its nearside is the p2 kerb; on the
     ;; other approach it is the p1 kerb
     (setq lh (if (= (atoi (ms-getd "ASLStopLine" "200")) 300) 0.3 0.2))
     (if (member sl '("Two-way" "One-way"))
       (foreach y (list (+ tot ds) (- ds))
         (cond
           ((= sl "Two-way")
            (if (> (* sgn y) 0)
              (ms-cr-line (list (ms-cf-pt 0 (* sgn y)) (ms-cf-pt 2 (* sgn y))) nil lh)
              (ms-cr-line (list (ms-cf-pt 1 (* sgn y)) (ms-cf-pt 0 (* sgn y))) nil lh)))
           ((or (and (> y 0) (> side (/ tot 2.0))) (and (< y 0) (<= side (/ tot 2.0))))
            (ms-cr-line (list (ms-cf-pt 1 (* sgn y)) (ms-cf-pt 2 (* sgn y))) nil lh)))))
     (if (/= dm "No")
       (progn
         ;; far enough out to miss a dropped kerb's footway ramp
         (setq y rows off (* sc (+ 1.2 (/ (* (ms-num "KerbHeight" 100.0) (ms-cr-set "RampGradient" 20.0 12.0 nil)) 1000.0))))
         (while (cdr y)
           (ms-cr-dim (ms-cr-pt p1 a (ms-cf-far rows sgn) (* sgn (car y))) (ms-cr-pt p1 a (ms-cf-far rows sgn) (* sgn (cadr y)))
                      (ms-cr-pt p1 a (+ (ms-cf-far rows sgn) off) (* sgn (car y))))
           (setq y (cdr y)))))
     (ms-cr-check (if k2 k2 k) w1)
     (if k2 (progn (ms-cr-check "Gap" gap) (ms-cr-check "Equestrian" w2)))
     (if (or k2 (= k "Equestrian"))
       (princ "\nEquestrian crossing: no tactile paving, at least a 25 mm kerb upstand, and the push button at least 1.5 m high and about 2 m or more back from the kerb (TSM 6, 22.2.4 and 22.3.3)."))))
  (oldback))

;; ---- detection zones -----------------------------------------------------
;; The manual gives no size for these (they follow the detector maker's setup),
;; so the kerbside depth is only a starting value from the settings.
(defun c:MSDetectZone (/ sc k p1 p2 p3 a len d e)
  (oldstuff) (ms-kerb-snaps) (ms-textstyle)
  (setq sc (ms-scale))
  (initget "Kerbside On-crossing")
  (setq k (getkword "\nDetection zone [Kerbside/On-crossing] <Kerbside>: "))
  (if (null k) (setq k "Kerbside"))
  (if (= k "Kerbside")
    (progn (setq p1 (getpoint "\nWaiting area, first end along the kerb: "))
           (if p1 (setq p2 (getpoint p1 "\nOther end along the kerb: ")))
           (if p2 (setq p3 (getpoint p2 "\nFootway side of the kerb: "))))
    (progn (setq p1 (getpoint "\nEdge of the crossing, at one kerb: "))
           (if p1 (setq p2 (getpoint p1 "\nThe same edge, at the other kerb: ")))
           (if p2 (setq p3 (getpoint p2 "\nOther edge of the crossing: ")))))
  (if p3
    (progn
      (setq p1 (ms-2d p1) p2 (ms-2d p2) a (angle p1 p2) len (distance p1 p2) d (ms-cr-off p1 a p3))
      (if (= k "Kerbside")
        (setq d (* (if (< d 0) -1.0 1.0) sc
                   (ms-cr-ask "Depth of the zone back from the kerb" (ms-num "KerbsideZoneDepth" 2.0) 0.1 nil "a depth is needed"))))
      (if (or (< len 1e-6) (< (abs d) 1e-6))
        (princ "\nThe zone has no area.")
        (progn
          (setvar "osmode" 0)
          (ms-layer (ms-getd "DetectionLayer" "MS_Detection") (ms-colour "DetectionColour" 4))
          (ms-load-ltype "300-150")
          (setvar "celtype" "300-150")
          (setq e (ms-pline (list p1 p2 (ms-cr-pt p1 a len d) (ms-cr-pt p1 a 0 d)) 0.0 T))
          (ms-plinegen e)
          (command "_.chprop" e "" "_S" sc "")
          (setvar "celtype" "Continuous")
          (ms-cr-text (ms-cr-pt p1 a (/ len 2.0) (/ d 2.0)) a
                      (min (ms-cr-texth) (* 0.4 (abs d)) (/ len 22.0))
                      (if (= k "Kerbside") "KERBSIDE DETECTION" "ON-CROSSING DETECTION"))
          (princ (strcat "\n" k " detection zone " (ms-cr-m len) " x " (ms-cr-m (abs d)) "."))
          (if (and (= k "On-crossing") (> (abs d) (* 4.001 sc)))
            (princ "\nThe crossing is over 4 m wide: two sets of parallel detectors will be needed (TSM 6, 18.7.4)."))
          (if (= k "On-crossing")
            (princ "\nOn-crossing detection cannot be used with a pedestrian countdown (TSM 6, 18.7.5)."))))))
  (oldback))

;; ---- dropped kerbs -------------------------------------------------------
;; The lowered length with a dropper kerb at each end, and the footway ramp
;; behind it, 1 in 20 recommended and 1 in 12 at most (TSM 6, 15.2.4). At an
;; equestrian crossing the kerb keeps at least a 25 mm upstand (22.3.3).
(defun c:MSDropKerb (/ sc k p1 p2 p3 a len s tr kw rise g run h w1 w2)
  (oldstuff) (ms-kerb-snaps) (ms-textstyle)
  (setq sc (ms-scale) g (ms-cr-set "RampGradient" 20.0 12.0 nil)
        tr (* sc (/ (ms-num "KerbDropperLength" 915.0) 1000.0)) kw (* 0.125 sc))
  (initget "Flush Equestrian")
  (setq k (getkword "\nDropped kerb: Flush, or Equestrian with a 25 mm upstand [Flush/Equestrian] <Flush>: "))
  (if (null k) (setq k "Flush"))
  (setq p1 (getpoint "\nFirst end of the lowered kerb, on the kerb line: "))
  (if p1 (setq p2 (getpoint p1 "\nOther end of the lowered kerb: ")))
  (if p2 (setq p3 (getpoint p2 "\nFootway side of the kerb: ")))
  (if p3
    (progn
      (setq p1 (ms-2d p1) p2 (ms-2d p2) a (angle p1 p2) len (distance p1 p2)
            s (if (< (ms-cr-off p1 a p3) 0) -1.0 1.0))
      (setq rise (max 0.0 (- (ms-num "KerbHeight" 100.0) (if (= k "Equestrian") 25.0 0.0)))
            run (* sc (/ (* rise g) 1000.0)) h (ms-cr-texth))
      (if (< len 1e-6)
        (princ "\nThe two ends are the same point.")
        (progn
          (setvar "osmode" 0)
          (ms-layer (ms-getd "DroppedKerbLayer" "MS_DroppedKerb") (ms-colour "DroppedKerbColour" 30))
          ;; the lowered kerb, then the two droppers with their fall line
          (ms-cr-line (list p1 p2 (ms-cr-pt p1 a len (* s kw)) (ms-cr-pt p1 a 0 (* s kw)) p1) nil 0.0)
          (foreach x (list (list 0.0 (- tr)) (list len (+ len tr)))
            (ms-cr-line (list (ms-cr-pt p1 a (car x) 0) (ms-cr-pt p1 a (cadr x) 0) (ms-cr-pt p1 a (cadr x) (* s kw))
                              (ms-cr-pt p1 a (car x) (* s kw)) (ms-cr-pt p1 a (cadr x) 0)) nil 0.0))
          ;; the footway ramp, its sides running out to the ends of the droppers
          (if (> run kw)
            (progn
              (ms-cr-line (list (ms-cr-pt p1 a (- tr) (* s kw)) (ms-cr-pt p1 a 0 (* s (+ kw run)))
                                (ms-cr-pt p1 a len (* s (+ kw run))) (ms-cr-pt p1 a (+ len tr) (* s kw))) nil 0.0)
              (ms-cr-line (list (ms-cr-pt p1 a 0 (* s kw)) (ms-cr-pt p1 a 0 (* s (+ kw run)))) nil 0.0)
              (ms-cr-line (list (ms-cr-pt p1 a len (* s kw)) (ms-cr-pt p1 a len (* s (+ kw run)))) nil 0.0)))
          (setq w1 (strcat "DROPPED KERB " (ms-cr-m len))
                w2 (strcat (if (= k "Flush") "FLUSH" "25mm MIN UPSTAND") ", RAMP 1:" (rtos g 2 0)))
          (setq h (min h (/ len (max (strlen w1) (strlen w2)))))
          (foreach x (list (list w1 0.9) (list w2 -0.9))
            (ms-cr-text (polar (ms-cr-pt p1 a (/ len 2.0) (* s (+ kw (if (> run (* 4.0 h)) (/ run 2.0) (+ run (* 2.5 h))))))
                               (+ (ms-cr-read a) (/ pi 2)) (* h (cadr x)))
                        a h (car x)))
          (princ (strcat "\nDropped kerb " (ms-cr-m len) ", " (if (= k "Flush") "flush" "25 mm upstand, no tactile paving (TSM 6, 22.3.3)")
                         ", droppers " (rtos (ms-num "KerbDropperLength" 915.0) 2 0) " mm each side, footway ramp 1 in " (rtos g 2 0) ", " (ms-cr-m run) " long."))
          (if (= k "Flush")
            (princ "\nLower the full width of the crossing, both sides of the road, with blister paving across it (TSM 6, 15.2.4 and 15.3.5)."))))))
  (oldback))

;; ---- a complete crossing -------------------------------------------------
;; Everything MSCrossing draws, with the zig-zags and terminal lines (diagram
;; 1001.3), blister paving and dropped kerbs. The kerbs are taken as straight
;; and square to the line picked across the road. MSCrossing is separate.
;; TSM 6, 15.8.1 to 15.8.9 and Figures 15-3 to 15-7.

;; one zig-zag line of n marks in the frame (o a): it starts at y0 (outside the
;; stop or terminal line) and runs in the direction dir. Its guide lines are 500
;; apart with the outer one at x, the other one towards xs (1 or -1).
(defun ms-fc-zig (o a x xs y0 dir n / i sc xa xb ya yb)
  (setq sc (ms-scale) i 0)
  (while (< i n)
    (setq ya (+ y0 (* dir sc (+ 0.16 (* i 2.129)))) yb (+ ya (* dir sc 1.959))
          xa (+ x (* xs sc (if (= (rem i 2) 0) 0.05 0.45))) xb (+ x (* xs sc (if (= (rem i 2) 0) 0.45 0.05))))
    (setq *ms-zz* (cons (ms-cr-line (list (ms-cr-pt o a xa ya) (ms-cr-pt o a xb yb)) nil 0.1) *ms-zz*))
    (setq i (1+ i))))
;; a 600 x 200 terminal line starting at x, its middle at y
(defun ms-fc-term (o a x xs y / sc)
  (setq sc (ms-scale))
  (setq *ms-zz* (cons (ms-cr-line (list (ms-cr-pt o a x y) (ms-cr-pt o a (+ x (* xs 0.6 sc)) y)) nil 0.2) *ms-zz*))
  (car *ms-zz*))
;; The zig-zag marks and terminal lines drawn since *ms-zz* was last emptied
;; become one MS-XXXXXXXXX block, based at pt, when the Zig-Zags as a Block
;; setting is Yes.
(defun ms-zz-done (pt)
  (if (and *ms-zz* (= (strcase (ms-getd "ZigZagBlock" "No")) "YES"))
    (ms-combine (reverse *ms-zz*) (ms-2d pt) 0.0))
  (setq *ms-zz* nil))

;; ---- zig-zags on their own -------------------------------------------------
;; One line of zig-zags along a kerb (diagram 1001.3), drawn as the complete and
;; zebra crossings draw theirs: marks of 2 m, 100 wide, between guide lines 500
;; apart, the outer one ZigZagOffset from the kerb, and a 600 x 200 terminal
;; line at the far end. They follow the kerb line picked, which can be a line,
;; an arc, a circle, a polyline with arcs or a spline.
;; TSM 6, 15.8.1 to 15.8.9.

;; The kerb as a list of points, arcs and splines in short straight pieces.
(defun ms-kz-arc (c r a0 sw / n i l)
  ;; pieces of 2 degrees, or shorter on a large radius so none is over 5 mm off the arc
  (setq n (max 2 (fix (+ 1 (/ (abs sw) (min (degrad 2.0) (sqrt (/ (* 0.04 (ms-scale)) (max r 1e-6)))))))) i 0)
  (while (<= i n) (setq l (cons (polar c (+ a0 (* sw (/ i (float n)))) r) l) i (1+ i)))
  (reverse l))
(defun ms-kz-bulge (p1 p2 b / th c sg r cen)
  (setq th (* 4.0 (atan (abs b))) c (distance p1 p2) sg (if (< b 0) -1.0 1.0)
        r (/ c (* 2.0 (sin (/ th 2.0))))
        cen (polar p1 (+ (angle p1 p2) (* sg (- (/ pi 2) (/ th 2.0)))) r))
  (ms-kz-arc cen r (angle cen p1) (* sg th)))
;; a point of a NURBS curve at u (de Boor), cp of (x*w y*w w)
(defun ms-kz-nurbs (u p kn cp / k i j d nd a r)
  (setq k p)
  (while (and (< k (- (length kn) p 2)) (>= u (nth (1+ k) kn))) (setq k (1+ k)))
  (setq i 0)
  (while (<= i p) (setq d (cons (nth (+ (- k p) i) cp) d) i (1+ i)))
  (setq d (reverse d) r 1)
  (while (<= r p)
    (setq j 0 nd nil)
    (while (<= j p)
      (if (< j r)
        (setq nd (cons (nth j d) nd))
        (setq i (+ j (- k p))
              a (/ (- u (nth i kn)) (max 1e-12 (- (nth (+ j 1 (- k r)) kn) (nth i kn))))
              nd (cons (mapcar (function (lambda (x y) (+ (* (- 1 a) x) (* a y)))) (nth (1- j) d) (nth j d)) nd)))
      (setq j (1+ j)))
    (setq d (reverse nd) r (1+ r)))
  (setq d (last d))
  (list (/ (car d) (caddr d)) (/ (cadr d) (caddr d))))
(defun ms-kz-points (e / d ty l pv b bl n i u0 u1 kn cp w p)
  (setq d (entget e) ty (cdr (assoc 0 d)))
  (cond
    ((= ty "LINE") (list (ms-2d (cdr (assoc 10 d))) (ms-2d (cdr (assoc 11 d)))))
    ((= ty "ARC")
     (setq u0 (cdr (assoc 50 d)) u1 (cdr (assoc 51 d)))
     (if (< u1 u0) (setq u1 (+ u1 (* 2 pi))))
     (ms-kz-arc (ms-2d (cdr (assoc 10 d))) (cdr (assoc 40 d)) u0 (- u1 u0)))
    ((= ty "CIRCLE") (ms-kz-arc (ms-2d (cdr (assoc 10 d))) (cdr (assoc 40 d)) 0.0 (* 2 pi)))
    ((= ty "LWPOLYLINE")
     (foreach x d
       (cond ((= (car x) 10) (setq pv (cons (ms-2d (cdr x)) pv) bl (cons 0.0 bl)))
             ((and (= (car x) 42) bl) (setq bl (cons (cdr x) (cdr bl))))))
     (setq pv (reverse pv) bl (reverse bl))
     (if (= 1 (logand 1 (cdr (assoc 70 d)))) (setq pv (append pv (list (car pv)))))
     (setq l (list (car pv)) i 0)
     (while (< i (1- (length pv)))
       (setq b (nth i bl))
       (setq l (append l (if (and b (> (abs b) 1e-9)) (cdr (ms-kz-bulge (nth i pv) (nth (1+ i) pv) b))
                           (list (nth (1+ i) pv))))
             i (1+ i)))
     l)
    ((= ty "SPLINE")
     (foreach x d
       (cond ((= (car x) 40) (setq kn (cons (cdr x) kn)))
             ((= (car x) 10) (setq cp (cons (cdr x) cp)))
             ((= (car x) 41) (setq w (cons (cdr x) w)))))
     (setq kn (reverse kn) cp (reverse cp) w (reverse w) p (cdr (assoc 71 d)))
     (if (/= (length w) (length cp)) (setq w (mapcar (function (lambda (x) 1.0)) cp)))
     (setq cp (mapcar (function (lambda (q ww) (list (* ww (car q)) (* ww (cadr q)) ww))) cp w)
           u0 (nth p kn) u1 (nth (- (length kn) p 1) kn) n (max 40 (* 12 (length cp))) i 0)
     (while (<= i n)
       (setq l (cons (ms-kz-nurbs (+ u0 (* (- u1 u0) (/ i (float n)))) p kn cp) l) i (1+ i)))
     (reverse l))))
;; *ms-kz*: the points and the distance along the kerb at each
(defun ms-kz-set (pts / t0 dl q)
  (setq t0 0.0 q (car pts) dl nil)
  (foreach p pts (setq t0 (+ t0 (distance q p)) dl (cons t0 dl) q p))
  (setq *ms-kz* (list pts (reverse dl))))
;; the distance along the kerb of the point on it nearest to q
(defun ms-kz-station (q / p d best bs a b ab tt c dd)
  (setq p (car *ms-kz*) d (cadr *ms-kz*) q (ms-2d q))
  (while (cdr p)
    (setq a (car p) b (cadr p) ab (distance a b)
          tt (if (> ab 1e-9) (/ (+ (* (- (car q) (car a)) (- (car b) (car a))) (* (- (cadr q) (cadr a)) (- (cadr b) (cadr a)))) (* ab ab)) 0.0)
          tt (max 0.0 (min 1.0 tt)) c (polar a (angle a b) (* tt ab)) dd (distance c q))
    (if (or (null best) (< dd best)) (setq best dd bs (+ (car d) (* tt ab))))
    (setq p (cdr p) d (cdr d)))
  bs)
;; the point on the kerb at the distance s along it, and the angle of the kerb
;; there; beyond the ends the kerb is carried on straight
(defun ms-kz-at (s / p d)
  (setq p (car *ms-kz*) d (cadr *ms-kz*))
  (while (and (cddr p) (> s (cadr d))) (setq p (cdr p) d (cdr d)))
  (while (and (cdr p) (< (distance (car p) (cadr p)) 1e-9) (cddr p)) (setq p (cdr p) d (cdr d)))
  (list (polar (car p) (angle (car p) (cadr p)) (- s (car d))) (angle (car p) (cadr p))))
;; a point x into the road from the kerb, y along the zig-zags from their start
(defun ms-kz-pt (x y / k)
  (setq k (ms-kz-at (+ (car *ms-kz-f*) (* (cadr *ms-kz-f*) y))))
  (polar (car k) (+ (cadr k) (if (< (cadr *ms-kz-f*) 0) pi 0.0) (* (caddr *ms-kz-f*) (/ pi 2))) x))
;; the most marks that fit in len, 2 to 18
(defun ms-kz-fit (len y0 / sc)
  (setq sc (ms-scale))
  (max 2 (min 18 (fix (+ (/ (- (/ len sc) y0 0.35) 2.129) 0.001)))))
;; draw the zig-zags along *ms-kz* from the distance s1 towards s2, on side
;; (1 left of the way they run, -1 right), term "Yes" or "No", n marks or nil to
;; fit. centre T: on a centre line, the marks and terminal lines centred on it
;; (as the crossings draw them), else ZigZagOffset out from the kerb.
(defun ms-kz-draw (s1 s2 side term n centre / sc zo tz y0 mlen i ya yb xa xb)
  (setq sc (ms-scale) *ms-kz-f* (list s1 (if (< s2 s1) -1.0 1.0) side)
        y0 (if (= term "Yes") 0.2 0.0))
  (if (null n) (setq n (ms-kz-fit (abs (- s2 s1)) y0)))
  (setq zo (if centre (* -0.25 sc) (* sc (/ (ms-cr-set "ZigZagOffset" 200.0 0.0 2000.0) 1000.0)))
        tz (if centre (* -0.3 sc) zo)
        mlen (* sc (+ (* n 2.129) 0.15)) *ms-zz* nil i 0)
  (setvar "osmode" 0)
  (if (= term "Yes") (ms-kz-line tz (* 0.1 sc) (+ tz (* 0.6 sc)) (* 0.1 sc) 0.2))
  (while (< i n)
    (setq ya (* sc (+ y0 0.16 (* i 2.129))) yb (+ ya (* sc 1.959))
          xa (+ zo (* sc (if (= (rem i 2) 0) 0.05 0.45))) xb (+ zo (* sc (if (= (rem i 2) 0) 0.45 0.05))))
    (ms-kz-line xa ya xb yb 0.1)
    (setq i (1+ i)))
  (setq ya (+ (* sc y0) mlen (* 0.1 sc)))
  (ms-kz-line tz ya (+ tz (* 0.6 sc)) ya 0.2)
  (ms-zz-done (car (ms-kz-at s1)))
  (princ (strcat "\nZig-zags: " (itoa n) " marks of 2 m, " (ms-cr-m (+ (* y0 sc) mlen (* 0.2 sc)))
                 " from the start to the far side of the terminal line"
                 (if (> (+ (* y0 sc) mlen (* 0.2 sc)) (+ (abs (- s2 s1)) (* 0.01 sc))) ", longer than the length picked" "")
                 (if (< n 8) ", fewer than the standard 8 (TSM 6, 15.8.9)." " (TSM 6, 15.8.8).")))
  n)
(defun ms-kz-line (x1 y1 x2 y2 w)
  (setq *ms-zz* (cons (ms-cr-line (list (ms-kz-pt x1 y1) (ms-kz-pt x2 y2)) nil w) *ms-zz*)))

;; term = "Yes" for a terminal line at the start as well (where there is no stop
;; or give way line), "No" without, nil to ask. The ribbon's Zig-Zags window
;; sets *MS-ZZ-OPTS* to (term marks position flip), marks nil to fit the length
;; picked, position "Kerb" or "Centre", flip "Yes" to start a centre line's
;; first mark on the other side of the line (its left, looking along it).
(defun ms-zigzag (term / sc es e ty pts p1 p2 p3 s1 s2 k side n def ok pos wh flip)
  (oldstuff) (ms-kerb-snaps)
  (T_Lines)
  (setq sc (ms-scale))
  (if *MS-ZZ-OPTS* (setq term (car *MS-ZZ-OPTS*) n (cadr *MS-ZZ-OPTS*) pos (caddr *MS-ZZ-OPTS*)
                         flip (cadddr *MS-ZZ-OPTS*) ok T))
  (setq *MS-ZZ-OPTS* nil)
  (if (and (null pos) (null term))
    (progn (initget "Kerb Centre")
           (setq pos (getkword "\nZig-zags along a Kerb or on the Centre line of the road [Kerb/Centre] <Kerb>: "))))
  (setq pos (if (= pos "Centre") "Centre" "Kerb") wh (if (= pos "Centre") "centre line" "kerb"))
  (while (and (null pts) (setq es (entsel (strcat "\nSelect the " wh " to follow, or <Enter> to pick two points: "))))
    (setq e (car es) ty (cdr (assoc 0 (entget e))))
    (if (member ty '("LINE" "ARC" "CIRCLE" "LWPOLYLINE" "SPLINE"))
      (setq pts (ms-kz-points e))
      (princ (strcat "\nThe " wh " must be a line, arc, circle, polyline or spline."))))
  (setq p1 (getpoint (strcat "\nStart of the zig-zags " (if (= pos "Centre") "on the centre line" "at the kerb")
                             ", at the stop or give way line: ")))
  (if p1 (setq p2 (getpoint p1 (if pts (strcat "\nEnd of the zig-zags, further along the " wh ": ")
                                  (strcat "\nAlong the same " wh ", to where the zig-zags end: ")))))
  (if p2 (setq p3 (if (= pos "Centre") p2 (getpoint "\nSide of the kerb the road is on: "))))
  (cond
    ((null p3))
    (T
     (ms-kz-set (if pts pts (list (ms-2d p1) (ms-2d p2))))
     (setq s1 (ms-kz-station p1) s2 (ms-kz-station p2))
     (if (< (abs (- s2 s1)) (* 1.0 sc))
       (princ (strcat "\nThe start and end are less than 1 m apart along the " wh "."))
       (progn
         (setq k (ms-kz-at (ms-kz-station p3)))
         (if (< s2 s1) (setq k (list (car k) (+ (cadr k) pi))))
         (setq side (if (or (= pos "Centre") (>= (ms-cr-off (car k) (cadr k) p3) 0)) 1.0 -1.0))
         (if (and (= pos "Centre") (not ok))
           (progn (initget "Yes No")
                  (setq flip (getkword "\nFlip, so the first mark starts on the left of the line looking along it [Yes/No] <No>: "))))
         (if (and (= pos "Centre") (= flip "Yes")) (setq side -1.0))
         (if (null term)
           (progn (initget "Yes No")
                  (setq term (getkword "\nTerminal line at the start as well, where there is no stop or give way line [Yes/No] <No>: "))))
         (if (null term) (setq term "No"))
         (if (not ok)
           (progn
             (setq def (ms-kz-fit (abs (- s2 s1)) (if (= term "Yes") 0.2 0.0)))
             (while (null n)
               (initget 6)
               (setq n (getint (strcat "\nZig-zag marks, 2 to 18 <" (itoa def) ">: ")))
               (if (null n) (setq n def))
               (if (or (< n 2) (> n 18)) (progn (princ "\nThat must be 2 to 18 marks (TSM 6, 15.8.8 and 15.8.9).") (setq n nil))))))
         (ms-kz-draw s1 s2 side term n (= pos "Centre"))))))
  (oldback))
(defun c:MSZigZag () (ms-zigzag nil))
;; the old commands: with a terminal line at both ends, or at the far end only
(defun c:Mzig () (ms-zigzag "Yes"))
(defun c:Mzag () (ms-zigzag "Yes"))
(defun c:Mzigs () (ms-zigzag "No"))
(defun c:Mzags () (ms-zigzag "No"))

;; blister paving at one kerb. sp = right hand corner facing the road, ang =
;; along the kerb to the left, rear = kerb to the back of the footway (L shape)
(defun ms-fc-tactile (sp ang width kind rear / sc size rows d td p)
  (setq sc (ms-scale) size (* (/ (ms-num "TactileSize" 400.0) 1000.0) sc) rows (if (= kind "Three-rows") 3 2))
  (ms-tactile-setup)
  (ms-tactile-rows sp ang width size rows (* 0.05 sc))
  (if (= kind "L-shape")
    (progn
      (setq d (* 2 size))
      (while (> (setq td (min size (- rear d))) (* 0.05 sc))
        (setq p (polar sp (+ ang (/ pi 2)) d))
        (repeat 3 (ms-square p ang td size) (setq p (polar p ang size)))
        (setq d (+ d size))))))

;; a dropped kerb from y0 to y1 along the kerb at x, the footway towards xs.
;; Returns nothing; run = length of the footway ramp.
(defun ms-fc-kerb (o a x xs y0 y1 run / sc kw tr)
  (setq sc (ms-scale) kw (* 0.125 sc) tr (* sc (/ (ms-num "KerbDropperLength" 915.0) 1000.0)))
  (ms-layer (ms-getd "DroppedKerbLayer" "MS_DroppedKerb") (ms-colour "DroppedKerbColour" 30))
  (ms-cr-line (list (ms-cr-pt o a x y0) (ms-cr-pt o a x y1) (ms-cr-pt o a (+ x (* xs kw)) y1)
                    (ms-cr-pt o a (+ x (* xs kw)) y0) (ms-cr-pt o a x y0)) nil 0.0)
  (foreach e (list (list y0 (- y0 tr)) (list y1 (+ y1 tr)))
    (ms-cr-line (list (ms-cr-pt o a x (car e)) (ms-cr-pt o a x (cadr e)) (ms-cr-pt o a (+ x (* xs kw)) (cadr e))
                      (ms-cr-pt o a (+ x (* xs kw)) (car e)) (ms-cr-pt o a x (cadr e))) nil 0.0))
  (if (> run kw)
    (progn
      (ms-cr-line (list (ms-cr-pt o a (+ x (* xs kw)) (- y0 tr)) (ms-cr-pt o a (+ x (* xs (+ kw run))) y0)
                        (ms-cr-pt o a (+ x (* xs (+ kw run))) y1) (ms-cr-pt o a (+ x (* xs kw)) (+ y1 tr))) nil 0.0)
      (foreach y (list y0 y1)
        (ms-cr-line (list (ms-cr-pt o a (+ x (* xs kw)) y) (ms-cr-pt o a (+ x (* xs (+ kw run))) y)) nil 0.0)))))

(defun c:MSFullCrossing (/ ks sc k k2 k1 p1 p2 p3 a len sgn rows tot w1 gap w2 sl ds mid side n tk rear dk dm
                           lh y yy dir ye app kw g rise runf rune off lo hi mlen)
  (oldstuff) (ms-kerb-snaps)
  (T_Lines) (ms-textstyle)
  (setq *ms-cr-o* *MS-CR-OPTS* *MS-CR-OPTS* nil)
  (setq sc (ms-scale) kw (* 0.125 sc))
  (setq k (cond ((ms-cro "kind")) (T (initget "Pedestrian Toucan Equestrian Parallel") (getkword "\nComplete crossing: Pedestrian (Puffin), Toucan, Equestrian, or Parallel equestrian and other (Pegasus) [Pedestrian/Toucan/Equestrian/Parallel] <Pedestrian>: "))))
  (if (null k) (setq k "Pedestrian"))
  (if (= k "Parallel")
    (progn (setq k2 (cond ((ms-cro "k2")) (T (initget "Toucan Pedestrian") (getkword "\nThe crossing beside the equestrian one [Toucan/Pedestrian] <Toucan>: "))))
           (if (null k2) (setq k2 "Toucan"))))
  (setq k1 (if k2 k2 k))
  (setq ks (ms-cf-ask))
  (setq p1 (getpoint (strcat "\nEdge of the " (strcase k1 T) " crossing, at one kerb: ")))
  (if p1 (setq p2 (getpoint p1 "\nThe same edge, at the other kerb: ")))
  (if p2 (setq p3 (getpoint (if k2 "\nSide of that edge the crossings are on: " "\nSide of that edge the crossing is on: "))))
  (cond
    ((null p3))
    ((< (distance (ms-2d p1) (ms-2d p2)) (* 2.0 sc)) (princ "\nThe two kerbs are less than 2 m apart."))
    (T
     (setq p1 (ms-cf-start ks (ms-2d p1) (ms-2d p2)) p2 (cadr p1) p1 (car p1) a (angle p1 p2) len (distance p1 p2)
           sgn (if (< (ms-cr-off p1 a p3) 0) -1.0 1.0))
     (setq w1 (ms-cr-width-o "w1" k1 (cond ((= k1 "Toucan") 4.0) ((= k "Equestrian") 3.0) (T 2.4))))
     (setq rows (list 0.0 w1) tot w1)
     (if k2
       (setq gap (ms-cr-width-o "gap" "Gap" 3.0) w2 (ms-cr-width-o "w2" "Equestrian" 3.0)
             tot (+ w1 gap w2) rows (list 0.0 w1 (+ w1 gap) tot)))
     (setq sl (cond ((member (ms-cro "sl") '("Two-way" "One-way")) (ms-cro "sl")) (T (initget "Two-way One-way") (getkword "\nTwo-way or One-way road [Two-way/One-way] <Two-way>: "))))
     (if (null sl) (setq sl "Two-way"))
     (if (= sl "Two-way")
       (progn
         (setq mid (getpoint "\nCentre line of the road <half way between the kerbs>: "))
         (setq mid (if mid (ms-cr-along p1 a mid) (/ len 2.0)))
         (if (or (<= mid 0) (>= mid len)) (setq mid (/ len 2.0))))
       (progn
         (while (null side) (setq side (getpoint "\nPick a point on the approach, before the crossing: ")))
         (setq side (* sgn (ms-cr-off p1 a side)))))
     (setq ds (* sc (ms-cr-ds)))
     (setq g (fix (ms-cr-set "ZigZagMarks" 8.0 2.0 18.0)))
     (if (and (numberp (ms-cro "n")) (<= 2 (ms-cro "n") 18)) (setq n (fix (ms-cro "n"))))
     (while (null n)
       (initget 6)
       (setq n (getint (strcat "\nZig-zag marks on each side of the crossing, 2 to 18 <" (itoa g) ">: ")))
       (if (null n) (setq n g))
       (if (or (< n 2) (> n 18)) (progn (princ "\nThat must be 2 to 18 marks (TSM 6, 15.8.8 and 15.8.9).") (setq n nil))))
     (if (/= k "Equestrian")
       (progn
         (setq tk (cond ((ms-cro "tk")) (T (initget "L-shape Two-rows Three-rows None") (getkword "\nBlister paving at both kerbs: L-shape with a stem to the back of the footway, Two-rows, Three-rows or None [L-shape/Two-rows/Three-rows/None] <L-shape>: "))))
         (if (null tk) (setq tk "L-shape"))
         (if (= tk "L-shape")
           (setq rear (* sc (if (and (numberp (ms-cro "rear")) (>= (ms-cro "rear") 1.0)) (ms-cro "rear")
                              (ms-cr-ask "Kerb to the back of the footway" (ms-cr-set "FootwayWidth" 2.0 1.0 nil) 1.0 nil "for the stem of the L")))))))
     (setq dk (cond ((ms-cro "dk")) (T (initget "Yes No") (getkword "\nDraw the dropped kerbs [Yes/No] <Yes>: "))))
     (setq dm (cond ((ms-cro "dm")) (T (initget "Yes No") (getkword "\nDimension the crossing widths [Yes/No] <Yes>: "))))
     (ms-cf-mid mid)
     (setvar "osmode" 0)
     ;; the studs: 100 mm square, 600 mm apart
     (ms-load-ltype "studs")
     (setvar "celtype" "studs")
     (foreach y rows (ms-studs (ms-cf-pt 1 (* sgn y)) (ms-cf-pt 2 (* sgn y)) sc))
     (setvar "celtype" "Continuous")
     ;; stop lines, zig-zags and terminal lines on both sides. The terminal lines
     ;; are zo from the kerb. Nearside rule as in MSCrossing.
     (setq lh (if (= (atoi (ms-getd "ASLStopLine" "200")) 300) 0.3 0.2)
           mlen (* sc (+ (* n 2.129) 0.15)))
     (foreach y (list (+ tot ds) (- ds))
       (setq yy (* sgn y) dir (if (> yy 0) 1.0 -1.0) *ms-zz* nil)
       (setq app (or (= sl "Two-way") (and (> y 0) (> side (/ tot 2.0))) (and (< y 0) (<= side (/ tot 2.0))))
             ye (if app lh 0.2))
       ;; the stop line; a terminal line where there is none
       (cond ((not app))
             ((= sl "One-way") (ms-cr-line (list (ms-cf-pt 1 yy) (ms-cf-pt 2 yy)) nil lh))
             ((> yy 0) (ms-cr-line (list (ms-cf-pt 0 yy) (ms-cf-pt 2 yy)) nil lh))
             (T (ms-cr-line (list (ms-cf-pt 1 yy) (ms-cf-pt 0 yy)) nil lh)))
       ;; the marks start from the outside of the stop line, so all the lines stay level
       (ms-cf-zigs 1 yy dir n ye (or (not app) (and mid (> yy 0))))
       (ms-cf-zigs 2 yy dir n ye (or (not app) (and mid (<= yy 0))))
       (if mid (ms-cf-zigs 0 yy dir n ye nil))
       (ms-zz-done (ms-cf-pt 1 (* sgn y))))
     ;; the footway at both kerbs: dropped kerbs, then blister paving behind them
     (setq g (ms-cr-set "RampGradient" 20.0 12.0 nil) rise (ms-num "KerbHeight" 100.0)
           runf (* sc (/ (* rise g) 1000.0)) rune (* sc (/ (* (max 0.0 (- rise 25.0)) g) 1000.0))
           lo (min 0.0 (* sgn w1)) hi (max 0.0 (* sgn w1)))
     (foreach e '(1 2)
       (if (/= dk "No")
         (progn
           (ms-cf-kerb e lo hi (if (= k "Equestrian") rune runf))
           (if k2 (ms-cf-kerb e (min (* sgn (+ w1 gap)) (* sgn tot)) (max (* sgn (+ w1 gap)) (* sgn tot)) rune))))
       (if (and tk (/= tk "None")) (ms-cf-tactile e lo hi tk (if rear (- rear kw) 0.0))))
     (if (/= dm "No")
       (progn
         ;; clear of the footway ramp and the stem of the paving
         (setq y rows off (+ (- (ms-cf-far rows sgn) len) (max (+ kw runf) (if rear rear 0.0) (* 1.4 sc))))
         (while (cdr y)
           (ms-cr-dim (ms-cr-pt p1 a (+ len off) (* sgn (car y))) (ms-cr-pt p1 a (+ len off) (* sgn (cadr y)))
                      (ms-cr-pt p1 a (+ len off (* 1.0 sc)) (* sgn (car y))))
           (setq y (cdr y)))))
     (ms-cr-check k1 w1)
     (if k2 (progn (ms-cr-check "Gap" gap) (ms-cr-check "Equestrian" w2)))
     (princ (strcat "\nZig-zags: " (itoa n) " marks of 2 m on each side, " (ms-cr-m (+ mlen (* sc (+ lh 0.2)))) " from the stop line to the terminal line"
                    (if (< n 8) ", fewer than the standard 8 (TSM 6, 15.8.9)." " (TSM 6, 15.8.8).")))
     (ms-cf-report)
     (if (= sl "One-way") (princ "\nReplace any lane lines on the approach with zig-zags as well (TSM 6, 15.8.3)."))
     (if (or k2 (= k "Equestrian"))
       (princ "\nEquestrian crossing: no tactile paving, at least a 25 mm kerb upstand, and the push button at least 1.5 m high and about 2 m or more back from the kerb (TSM 6, 22.2.4 and 22.3.3)."))))
  (oldback))

;; ---- zebra crossings ------------------------------------------------------
;; Black and white stripes, give way lines, zig-zags and yellow globes, to TSM 6,
;; 16.2 and Figure 16-2 (diagrams 1001.3, 1001.4, 1001.5 and 4007). Only the white
;; stripes are drawn; the road shows as the black ones (16.2.10). They follow the
;; kerbs when these are selected (see the crossing frame above MSCrossing).
(defun T_Globe () (ms-layer (ReturnGlobeLayer) (ms-colour "GlobeColour" 2)))

;; (number of stripes, white width, width of the black one at each kerb), metres.
;; An odd number, so both kerbs have a black stripe: at most 1.3 m wide, the rest
;; equal and 0.5 to 0.715 m, or 0.38 to 0.84 m if the setting asks for it.
(defun ms-zeb-stripes (len / want n w)
  (setq want (/ (ms-cr-set "ZebraStripeWidth" 600.0 380.0 840.0) 1000.0)
        n (max 3 (1+ (* 2 (fix (+ (/ len want 2.0) 0.0001)))))
        w (max (min 0.5 want) (min (max 0.715 want) (/ len n))))
  (list n w (/ (- len (* (- n 2) w)) 2.0)))

;; a give way line of 500 marks and gaps, 200 wide, across the whole road at y
(defun ms-zeb-giveway (o a len y / sc n x)
  (setq sc (ms-scale) n (fix (+ (/ len sc) 0.5001)) x (/ (- len (* sc (- n 0.5))) 2.0))
  (repeat n
    (ms-cr-line (list (ms-cr-pt o a x y) (ms-cr-pt o a (+ x (* 0.5 sc)) y)) nil 0.2)
    (setq x (+ x sc))))

(defun c:MSZebra (/ ks sc p1 p2 p3 a len sgn w1 sl mid side ds n g tk rear dk dm st x yy dir y app kw rise runf lo hi off)
  (oldstuff) (ms-kerb-snaps)
  (T_Lines) (ms-textstyle)
  (setq *ms-cr-o* *MS-CR-OPTS* *MS-CR-OPTS* nil)
  (setq sc (ms-scale) kw (* 0.125 sc))
  (setq ks (ms-cf-ask))
  (setq p1 (getpoint "\nEdge of the zebra crossing, at one kerb: "))
  (if p1 (setq p2 (getpoint p1 "\nThe same edge, at the other kerb: ")))
  (if p2 (setq p3 (getpoint "\nSide of that edge the crossing is on: ")))
  (cond
    ((null p3))
    ((< (distance (ms-2d p1) (ms-2d p2)) (* 2.0 sc)) (princ "\nThe two kerbs are less than 2 m apart."))
    (T
     (setq p1 (ms-cf-start ks (ms-2d p1) (ms-2d p2)) p2 (cadr p1) p1 (car p1) a (angle p1 p2) len (distance p1 p2)
           sgn (if (< (ms-cr-off p1 a p3) 0) -1.0 1.0))
     (setq w1 (ms-cr-width-o "w1" "Zebra" 2.4))
     (setq sl (cond ((member (ms-cro "sl") '("Two-way" "One-way")) (ms-cro "sl")) (T (initget "Two-way One-way") (getkword "\nTwo-way or One-way road [Two-way/One-way] <Two-way>: "))))
     (if (null sl) (setq sl "Two-way"))
     (if (= sl "Two-way")
       (progn
         (setq mid (getpoint "\nCentre line of the road <half way between the kerbs>: "))
         (setq mid (if mid (ms-cr-along p1 a mid) (/ len 2.0)))
         (if (or (<= mid 0) (>= mid len)) (setq mid (/ len 2.0))))
       (progn
         (while (null side) (setq side (getpoint "\nPick a point on the approach, before the crossing: ")))
         (setq side (* sgn (ms-cr-off p1 a side)))))
     (setq ds (* sc (if (and (numberp (ms-cro "ds")) (<= 1.1 (ms-cro "ds") 10.0)) (ms-cro "ds")
                        (ms-cr-ask "Give way lines to the stripes" 1.1 1.1 10.0 "normally 1.1 to 3 m, TSM 6, 16.2.11"))))
     (setq g (fix (ms-cr-set "ZigZagMarks" 8.0 2.0 18.0)))
     (if (and (numberp (ms-cro "n")) (<= 2 (ms-cro "n") 18)) (setq n (fix (ms-cro "n"))))
     (while (null n)
       (initget 6)
       (setq n (getint (strcat "\nZig-zag marks on each side of the crossing, 2 to 18 <" (itoa g) ">: ")))
       (if (null n) (setq n g))
       (if (or (< n 2) (> n 18)) (progn (princ "\nThat must be 2 to 18 marks (TSM 6, 15.8.8 and 15.8.9).") (setq n nil))))
     (setq tk (cond ((ms-cro "tk")) (T (initget "L-shape Two-rows Three-rows None") (getkword "\nBlister paving at both kerbs: L-shape with a stem to the back of the footway, Two-rows, Three-rows or None [L-shape/Two-rows/Three-rows/None] <L-shape>: "))))
     (if (null tk) (setq tk "L-shape"))
     (if (= tk "L-shape")
       (setq rear (* sc (if (and (numberp (ms-cro "rear")) (>= (ms-cro "rear") 1.0)) (ms-cro "rear")
                          (ms-cr-ask "Kerb to the back of the footway" (ms-cr-set "FootwayWidth" 2.0 1.0 nil) 1.0 nil "for the stem of the L")))))
     (setq dk (cond ((ms-cro "dk")) (T (initget "Yes No") (getkword "\nDraw the dropped kerbs [Yes/No] <Yes>: "))))
     (setq dm (cond ((ms-cro "dm")) (T (initget "Yes No") (getkword "\nDimension the crossing width [Yes/No] <Yes>: "))))
     (ms-cf-mid mid)
     (setvar "osmode" 0)
     ;; the white stripes
     (setq st (ms-zeb-stripes (/ len sc)) x (* sc (+ (caddr st) (/ (cadr st) 2.0))))
     (repeat (/ (1- (car st)) 2)
       (ms-cr-line (ms-cf-stripe (/ x len) (* sgn w1)) nil (cadr st))
       (setq x (+ x (* 2.0 sc (cadr st)))))
     ;; optional studs, their outer edge 150 from the stripes (155 at most)
     (if (= (strcase (ms-getd "ZebraStuds" "No")) "YES")
       (progn
         (ms-load-ltype "studs")
         (setvar "celtype" "studs")
         (foreach y (list (* -0.1 sc) (+ w1 (* 0.1 sc)))
           (ms-studs (ms-cf-pt 1 (* sgn y)) (ms-cf-pt 2 (* sgn y)) sc))
         (setvar "celtype" "Continuous")))
     ;; give way lines, zig-zags and terminal lines on both sides. Where a one-way
     ;; road leaves the crossing there is no give way line, only terminal lines.
     (foreach y (list (+ w1 ds (* 0.1 sc)) (- (+ ds (* 0.1 sc))))
       (setq yy (* sgn y) dir (if (> yy 0) 1.0 -1.0) *ms-zz* nil
             app (or (= sl "Two-way") (and (> y 0) (> side (/ w1 2.0))) (and (< y 0) (<= side (/ w1 2.0)))))
       (if app
         (ms-zeb-giveway (ms-cf-pt 1 yy) a (distance (ms-cf-pt 1 yy) (ms-cf-pt 2 yy)) 0.0))
       (ms-cf-zigs 1 yy dir n 0.2 (not app))
       (ms-cf-zigs 2 yy dir n 0.2 (not app))
       (if mid (ms-cf-zigs 0 yy dir n 0.2 nil))
       (ms-zz-done (ms-cf-pt 1 (* sgn y))))
     ;; dropped kerbs, then blister paving behind them
     (setq g (ms-cr-set "RampGradient" 20.0 12.0 nil) rise (ms-num "KerbHeight" 100.0) runf (* sc (/ (* rise g) 1000.0))
           lo (min 0.0 (* sgn w1)) hi (max 0.0 (* sgn w1)))
     (if (/= dk "No")
       (progn (ms-cf-kerb 1 lo hi runf) (ms-cf-kerb 2 lo hi runf)))
     (if (/= tk "None")
       (progn (ms-cf-tactile 1 lo hi tk (if rear (- rear kw) 0.0))
              (ms-cf-tactile 2 lo hi tk (if rear (- rear kw) 0.0))))
     ;; a globe at each end, on the side traffic comes from: the nearside of each
     ;; approach (16.2.3; nearside rule as in MSCrossing), or both on a one-way approach
     (T_Globe)
     (foreach e (if (= sl "Two-way")
                  (list (list len (+ hi (* 0.35 sc))) (list 0.0 (- lo (* 0.35 sc))))
                  (progn (setq y (if (> (* sgn side) (/ (+ lo hi) 2.0)) (+ hi (* 0.35 sc)) (- lo (* 0.35 sc))))
                         (list (list 0.0 y) (list len y))))
       (ms-insert-at "T_Furniture" "Yellow Globe" nil
                     (if (> (car e) 0) (polar (ms-cf-pt 2 (cadr e)) a (* 0.6 sc)) (polar (ms-cf-pt 1 (cadr e)) (+ a pi) (* 0.6 sc))) sc (ms-deg a) nil))
     (if (/= dm "No")
       (progn
         (setq off (+ (- (ms-cf-far (list 0.0 w1) sgn) len) (max (+ kw runf) (if rear rear 0.0) (* 1.4 sc))))
         (ms-cr-dim (ms-cr-pt p1 a (+ len off) 0.0) (ms-cr-pt p1 a (+ len off) (* sgn w1))
                    (ms-cr-pt p1 a (+ len off (* 1.0 sc)) 0.0))))
     (ms-cr-check "Zebra" w1)
     (princ (strcat "\nStripes: " (itoa (car st)) ", " (rtos (* 1000.0 (cadr st)) 2 0) " mm wide, with black ones of "
                    (rtos (* 1000.0 (caddr st)) 2 0) " mm at the kerbs (TSM 6, 16.2.9)."))
     (if (> ds (* 3.001 sc)) (princ "\nThe give way lines are over 3 m from the stripes: only if necessary (TSM 6, 16.2.11)."))
     (princ (strcat "\nZig-zags: " (itoa n) " marks of 2 m on each side"
                    (if (< n 8) ", fewer than the standard 8 (TSM 6, 15.8.9)." " (TSM 6, 15.8.8).")))
     (ms-cf-report)
     (if (= sl "One-way") (princ "\nReplace any lane lines on the approach with zig-zags as well (TSM 6, 15.8.3)."))
     (princ "\nNot for roads with an 85th percentile speed of 35 mph or more without measures to slow traffic (TSM 6, 16.1.4).")))
  (oldback))

;;; ==========================================================================
;;;  Phase and head allocation table (MSPhaseTable), and the cable and chamber
;;;  schedule (MSCableSchedule) with its chamber labels (MSChamberLabel).
;;;  Both tables replace the one from the last run and save a CSV copy.
;;; ==========================================================================

;; ---- a table from rows of text -------------------------------------------
;; rows: ((style text text ...) ...), style "Head" (bold) or "Item". Built like
;; the equipment schedule. Returns the table, or nil if CADCraft made none.
(defun ms-tab-make (pt h lay col title heads rows st / plain bold oldts n nc ws w i j e0 tbl hd lines tw)
  (setq plain (if (tblsearch "STYLE" "Mini_Signals_Arial") "Mini_Signals_Arial" "Standard")
        bold (if (tblsearch "STYLE" "Mini_Signals_Arial_Bold") "Mini_Signals_Arial_Bold" plain)
        oldts (getvar "ctablestyle") n (length rows) nc (length heads))
  (if *ms-tab-into* (setq title (cadddr *ms-tab-into*)))     ; an edited title is kept
  ;; column widths from generous character widths
  (setq j 0)
  (while (< j nc)
    (setq w (* 0.9 h (strlen (nth j heads))))
    (foreach r rows (setq w (max w (* (if (= (car r) "Head") 0.9 0.8) h (strlen (nth (1+ j) r))))))
    (setq ws (append ws (list (+ w (* 2.0 h)))) j (1+ j)))
  (setq tw (- (* 0.9 1.3 h (+ 3 (strlen title))) (apply '+ ws)))   ; room for the title
  (if (> tw 0) (setq ws (append (reverse (cdr (reverse ws))) (list (+ (last ws) tw)))))
  (if *ms-tab-widths* (setq ws *ms-tab-widths*))
  (setq *ms-tab-w* (apply '+ ws))          ; for what goes under the table
  (ms-layer lay col)
  (setq e0 (entlast))
  (ms-run-script
    (append
      (if (tblsearch "LAYER" lay) nil
        (list (strcat "layer.new {\"name\":" (ms-json lay) ",\"color\":" (itoa col) "}")))
      (list
        (strcat "tablestyle {\"name\":" (ms-json st) ",\"textHeight\":" (ms-jnum (ms-tab-base))
                ",\"margin\":" (ms-jnum (* 0.3 h)) ",\"current\":true}"))
      (mapcar
        (function (lambda (s)
          (strcat "tablestyle.cellstyle {\"style\":" (ms-json st) ",\"name\":" (ms-json (car s)) ",\"textStyle\":"
                  (ms-json (cadr s)) ",\"textHeight\":" (ms-jnum (caddr s)) (ms-tab-gap h) ",\"align\":" (ms-json (cadddr s)) "}")))
        (list (list "Title" bold (* 1.3 h) "MC") (list "Header" bold h "ML") (list "Data" plain h "ML")
              (list "Head" bold h "ML")))
      (ms-tab-start pt (car ws) h (list (car heads)) (mapcar '(lambda (r) (list (cadr r))) rows) lay)))
  (setq tbl (ms-tab-done e0))
  (if tbl
    (progn
      (setq hd (ms-json (ms-ent-handle tbl)) j 1)
      (setq lines (list (strcat "properties.set {\"handles\":[" hd "],\"layer\":" (ms-json lay) ",\"color\":\"ByLayer\"}")))
      (while (< j nc)
        (setq lines (cons (strcat "table.insertcol {\"handle\":" hd ",\"width\":" (ms-jnum (nth j ws)) "}") lines))
        (setq lines (cons (strcat "table.set {\"handle\":" hd ",\"row\":1,\"col\":" (itoa j) ",\"text\":" (ms-json (nth j heads)) "}") lines))
        (setq j (1+ j)))
      (setq i 2)
      (foreach r rows
        (setq j 1)
        (while (< j nc)
          (if (/= (nth (1+ j) r) "")
            (setq lines (cons (strcat "table.set {\"handle\":" hd ",\"row\":" (itoa i) ",\"col\":" (itoa j)
                                      ",\"text\":" (ms-json (nth (1+ j) r)) "}") lines)))
          (setq j (1+ j)))
        (if (= (car r) "Head")
          (setq lines (cons (strcat "table.cellstyle {\"handle\":" hd ",\"style\":\"Head\",\"row\":" (itoa i) "}") lines)))
        (setq i (1+ i)))
      (setq lines (cons (strcat "table.merge {\"handle\":" hd ",\"row\":0,\"col\":0,\"rows\":1,\"cols\":" (itoa nc) "}") lines)
            lines (cons (ms-tab-title hd title) lines))
      (ms-run-script (reverse lines)))
    (progn (setq tbl nil) (princ "\nCADCraft did not make the table.")))
  (if oldts (vl-catch-all-apply 'setvar (list "ctablestyle" oldts)))
  tbl)

;; erase the tables on a layer (see ms-ig-erase-table)
(defun ms-tab-erase (lay / d)
  (if (tblsearch "LAYER" lay)
    (progn
      (entmake (list '(0 . "POINT") (cons 8 lay) '(10 0.0 0.0 0.0)))
      (setq d (ms-ent-handle (entlast)))
      (ms-run-script (list (strcat "select {\"handles\":[" (ms-json d) "]}")
                           (strcat "qselect {\"type\":\"Table\",\"layer\":" (ms-json lay) ",\"mode\":\"append\"}")
                           "erase.selection {}"
                           "select {\"clear\":true}")))))

;; a CSV copy beside a saved drawing; lines are lists of text
(defun ms-tab-csv (name lines / path f s)
  (if (/= (getvar "dwgprefix") "")
    (progn
      (setq path (strcat (getvar "dwgprefix") (vl-filename-base (getvar "dwgname")) " - " name ".csv"))
      (if (setq f (open path "w"))
        (progn
          (foreach l lines
            (setq s "")
            (foreach x l (setq s (strcat s (if (= s "") "" ",") (if (= x "") "\"\"" (ms-csv-field x)))))
            (write-line s f))
          (close f)
          (princ (strcat "\nCSV saved as " path)))
        (princ (strcat "\nCould not write " path " (is it open in another program?)."))))
    (princ "\nSave the drawing to have a CSV copy saved beside it.")))
(defun ms-tab-height () (* (/ (ms-num "ScheduleTextHeight" 500.0) 1000.0) (ms-scale)))
(defun ms-tab-join (l sep / s)
  (foreach x l (setq s (if s (strcat s sep x) x)))
  (if s s ""))
(defun ms-tab-in (x l) (if (member x l) l (append l (list x))))

;; ---- what is on the drawing ----------------------------------------------
;; every block reference in model space, with those inside combined MS- blocks:
;; (name point rotation scale top), top = the reference on the drawing itself.
;; The symbols of a key are left out (ms-key-symbol).
(defun ms-inv-walk (n pt rot sc top depth / b bp e d q)
  (if (and (wcmatch (strcase n) "MS-*") (< depth 10) (setq b (tblsearch "BLOCK" n)))
    (progn
      (setq bp (if (assoc 10 b) (cdr (assoc 10 b)) '(0.0 0.0)) e (cdr (assoc -2 b)))
      (while e
        (setq d (entget e))
        (if (= (cdr (assoc 0 d)) "INSERT")
          (progn
            (setq q (cdr (assoc 10 d)) q (list (* sc (- (car q) (car bp))) (* sc (- (cadr q) (cadr bp)))))
            (ms-inv-walk (cdr (assoc 2 d)) (ms-cr-pt pt rot (car q) (cadr q))
                         (+ rot (cdr (assoc 50 d))) (* sc (cdr (assoc 41 d))) top (1+ depth))))
        (setq e (entnext e))))
    (setq *ms-inv* (cons (list n (ms-2d pt) rot sc top) *ms-inv*))))
(defun ms-inv () (ms-tags-read) (ms-inv-all))
(defun ms-inv-all (/ ss i d keys p)
  (setq *ms-inv* nil keys (ms-key-texts))
  (if (setq ss (ms-ss-model (ssget "_X" '((0 . "INSERT")))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)) i (1+ i) p (cdr (assoc 10 d)))
        (if (not (ms-tab-skip d keys))
          (ms-inv-walk (cdr (assoc 2 d)) p (cdr (assoc 50 d)) (cdr (assoc 41 d)) (cdr (assoc -1 d)) 0)))))
  (setq *ms-inv* (reverse *ms-inv*)))

;; The letters and numbers placed by MSPhaseLetter / MSPoleNumber. CADCraft's
;; Lisp can't see a block's attributes, so its Data Extraction writes them to
;; CADCraft/ms-tags.csv, one line a block, and they are read back from there.
(defun ms-csv-split (s / i ch q f out)
  (setq i 1 f "")
  (while (<= i (strlen s))
    (setq ch (substr s i 1) i (1+ i))
    (cond ((= ch "\"") (if (and q (= (substr s i 1) "\"")) (setq f (strcat f "\"") i (1+ i)) (setq q (not q))))
          ((and (= ch ",") (not q)) (setq out (cons f out) f ""))
          (T (setq f (strcat f ch)))))
  (reverse (cons (vl-string-trim " \r" f) out)))
(defun ms-tags-read (/ path f l cols hc v)
  (setq path (ms-path "CADCraft/ms-tags.csv") *ms-tags* nil)
  (if (or (tblsearch "BLOCK" "Phase_Letter") (tblsearch "BLOCK" "Pole_Number"))
    (progn
      (if (setq f (open path "w")) (progn (write-line "" f) (close f)))   ; so an old list is never read
      (ms-run-script (list (strcat "dataextraction {\"blocks\":\"Phase_Letter,Pole_Number\",\"combine\":false,\"file\":"
                                   (ms-json path) "}")))
      (if (setq f (open path "r"))
        (progn
          (setq l (read-line f) cols (mapcar 'strcase (ms-csv-split (if l l ""))) hc (vl-position "HANDLE" cols))
          (while (setq l (read-line f))
            (setq l (ms-csv-split l) v "")
            (foreach k '("PHASE#" "POLE#")
              (if (and (= v "") (setq k (vl-position k cols)) (nth k l)) (setq v (vl-string-trim " " (nth k l)))))
            (if (and hc (nth hc l) (/= v "")) (setq *ms-tags* (cons (cons (strcase (nth hc l)) (strcase v)) *ms-tags*))))
          (close f)))
      (if (null hc) (princ "\nThe phase letters and pole numbers could not be read.")))))
;; ((text point) ...) for one of the two blocks
(defun ms-inv-tags (inv name / v out)
  (foreach b inv
    (if (and (= (strcase (car b)) (strcase name))
             (setq v (cdr (assoc (strcase (cdr (assoc 5 (entget (nth 4 b))))) *ms-tags*))))
      (setq out (cons (list v (cadr b)) out))))
  (reverse out))

;; the nearest item of l to p within reach; each item's point is its cadr
(defun ms-nearest (p l reach / best bd d)
  (foreach x l
    (setq d (distance p (cadr x)))
    (if (and (<= d reach) (or (null bd) (< d bd))) (setq best x bd d)))
  best)

;; poles and mast arms with their numbers: ((name point) ...). The closest pole
;; and number are paired first, and each number is used once.
(defun ms-poles (inv nums / poles pairs out used done p d)
  (foreach b inv
    (if (wcmatch (strcase (car b)) "MPOLE-*,MAST ARM-*,MPOLE")
      (if (not (ms-nearest (cadr b) poles (* 0.3 (ms-scale))))      ; a mast arm on its pole is one pole
        (setq poles (cons (list (length poles) (cadr b)) poles)))))
  (foreach q poles
    (foreach n nums
      (if (<= (setq d (distance (cadr q) (cadr n))) (* 5.0 (ms-scale)))
        (setq pairs (cons (list d q n) pairs)))))
  (foreach x (vl-sort pairs '(lambda (a b) (< (car a) (car b))))
    (if (and (not (member (cadr x) done)) (not (member (caddr x) used)))
      (setq done (cons (cadr x) done) used (cons (caddr x) used)
            out (cons (list (car (caddr x)) (cadr (cadr x))) out))))
  (foreach q poles (if (not (member q done)) (setq out (cons (list "?" (cadr q)) out))))
  (reverse out))

;; order for letters and numbers: A, B ... Z, A2; 1, 2, 10
(defun ms-tag< (a b)
  (cond ((and (wcmatch a "#*") (wcmatch b "#*") (/= (atoi a) (atoi b))) (< (atoi a) (atoi b)))
        ((/= (strlen a) (strlen b)) (< (strlen a) (strlen b)))
        (T (< a b))))

;; ---- phase and head allocation -------------------------------------------
;; A head belongs to the phase letter nearest to it. A head with a second lamp
;; of its own (a filter or indicative arrow, or the green cycle aspect) can have
;; two letters: the earlier is the head's phase and the later the arrow's (TSM 6,
;; 6.3.2: full phases are lettered before arrows).
;; a head as (base state kind arrow), or nil if the block is not a head
(defun ms-ph-kind (n / s st u)
  (setq s (ms-sched-split n) st (if (cadr s) (cadr s) "") u (strcase st))
  (cond
    ((member (car s) '("Mpri" "Msec"))
     (list (if (= (car s) "Mpri") "Primary" "Secondary") (ms-sched-type st)
           (cond ((wcmatch u "*- CYCLE") "Cycle") ((wcmatch u "*- TRAM") "Tram") ((wcmatch u "*- BUS") "Bus") (T "Traffic"))
           (cond ((wcmatch u "*RTIGA") "Right turn indicative arrow") ((wcmatch u "*LT FILTER") "Left turn filter arrow")
                 ((wcmatch u "*CYCLE FILTER") "Green cycle aspect"))))
    ((= (strcase (car s)) "MLLCS") (list "Low level" "Cycle" "Cycle" nil))
    ((= (strcase (car s)) "MWIGWAG") (list "Wig wag" "" "Wig wag" nil))
    ((= (car s) "Mped")
     (list "" st (cond ((wcmatch u "*EQUESTRIAN*") "Equestrian") ((wcmatch u "*TOUCAN*,*CYCLE*") "Toucan") (T "Pedestrian")) nil))))

;; Mast arms: (base tip) of each arm. The arm block runs from its insertion
;; point, at the pole, along the block's north for the length in its name.
(defun ms-arms (inv / out n l)
  (foreach b inv
    (if (wcmatch (strcase (car b)) "MAST ARM-*")
      (progn
        (setq n (substr (car b) 10) l (atof (substr n (1+ (cond ((vl-string-search "ARM " (strcase n)) (+ 4 (vl-string-search "ARM " (strcase n)))) (T 0))))))
        (if (> l 0)
          (setq out (cons (list (cadr b) (polar (cadr b) (+ (caddr b) (/ pi 2)) (* l (cadddr b)))) out))))))
  out)
;; the distance from p to the segment a-b
(defun ms-seg-dist (p a b / dx dy l u)
  (setq dx (- (car b) (car a)) dy (- (cadr b) (cadr a)) l (+ (* dx dx) (* dy dy)))
  (setq u (if (> l 0) (/ (+ (* (- (car p) (car a)) dx) (* (- (cadr p) (cadr a)) dy)) l) 0.0))
  (distance p (polar a (atan dy (if (= dx 0) 1e-12 dx)) (* (max 0.0 (min 1.0 u)) (sqrt l)))))
;; the pole a head at p is on: the nearest pole within reach, else the pole of
;; a mast arm passing within reach of it (the pole nearest the arm's base)
(defun ms-head-pole (p poles arms reach / x)
  (cond ((ms-nearest p poles reach))
        ((setq x (vl-some '(lambda (a) (if (<= (ms-seg-dist p (car a) (cadr a)) reach) a)) arms))
         (ms-nearest (car x) poles reach))))

;; every phase letter on the drawing, whichever table it goes in
(defun ms-ph-letters (/ *ms-u64-scope*) (mapcar 'car (ms-inv-tags (ms-inv-all) "Phase_Letter")))
;; rows: (letter type heads poles), and the notes to print
(defun ms-ph-rows (/ arms inv letters nums poles heads k f reach g best hp tops own l1 l2 near tags alloc rows
                     c kinds items ps ty notes x x2)
  (setq inv (ms-inv) letters (ms-inv-tags inv "Phase_Letter") nums (ms-inv-tags inv "Pole_Number")
        poles (ms-poles inv nums) reach (* (ms-num "PhaseReach" 5.0) (ms-scale))
        arms (ms-arms inv))
  ;; heads: (kind point top pole); the point is the middle of the symbol, not the pole
  (foreach b inv
    (if (setq k (ms-ph-kind (car b)))
      (progn
        (setq f (cond ((member (car k) '("Primary" "Secondary" "Wig wag")) 3.4) ((= (car k) "Low level") 1.6)
                      ((wcmatch (strcase (cadr k)) "FAR*") 3.0) (T 1.4)))
        (setq hp (polar (cadr b) (+ (caddr b) (/ pi 2)) (* f (cadddr b))))
        (setq x (ms-head-pole (cadr b) poles arms (* 1.5 (ms-scale))))
        (if (null x) (setq x (ms-nearest (cadr b) nums (* 5.0 (ms-scale)))))
        (setq heads (cons (list k hp (nth 4 b) (if (and x (/= (car x) "?")) (car x) "Not numbered")) heads)))))
  (setq heads (reverse heads))
  ;; the head each letter is nearest to, so a head can own two letters
  (foreach l letters
    (if (setq x (ms-nearest (cadr l) heads reach)) (setq near (cons (cons (car l) (caddr x)) near))))
  ;; alloc: (letter head arrow?)
  (foreach hd heads
    (setq own nil l2 nil)
    (if (cadddr (car hd))
      (progn
        (foreach n near (if (and (equal (cdr n) (caddr hd)) (not (member (car n) own))) (setq own (cons (car n) own))))
        (setq own (vl-sort own 'ms-tag<))))
    (if (cdr own)
      (setq l1 (car own) l2 (cadr own))
      (setq l1 (ms-nearest (cadr hd) letters reach) l1 (if l1 (car l1) "")))
    (setq alloc (cons (list l1 hd nil) alloc))
    (if l2 (setq alloc (cons (list l2 hd T) alloc))))
  (setq alloc (reverse alloc) *ms-ph-alloc* alloc)       ; Controller Forms reads it too
  (foreach l letters (setq tags (ms-tab-in (car l) tags)))
  (setq tags (vl-sort tags 'ms-tag<))
  (if (assoc "" alloc) (setq tags (append tags '(""))))
  (foreach tg tags
    (setq kinds nil items nil ps nil)
    (foreach a alloc
      (if (= (car a) tg)
        (progn
          (setq k (car (cadr a)))
          (setq kinds (ms-tab-in (if (caddr a) (cadddr k) (caddr k)) kinds))
          (setq x (if (caddr a) (strcat (strcase (substr (cadddr k) 1 1)) (substr (cadddr k) 2) " on " (strcase (car k) T))
                    (vl-string-trim " " (strcat (car k) " " (cadr k)))))
          (if (setq c (assoc x items)) (setq items (subst (cons x (1+ (cdr c))) c items))
            (setq items (append items (list (cons x 1)))))
          (setq ps (ms-tab-in (cadddr (cadr a)) ps)))))
    (setq ty (cond ((= tg "") "No phase letter")
                   ((null kinds) "No head found")
                   ((member "Traffic" kinds) (ms-tab-join (cons "Traffic" (vl-remove-if '(lambda (z) (or (= z "Traffic") (wcmatch z "*arrow,*aspect"))) kinds)) " / "))
                   (T (ms-tab-join kinds " / "))))
    (cond ((= tg "") (setq notes (cons (strcat (itoa (apply '+ (mapcar 'cdr items))) " head(s) have no phase letter within " (ms-cr-m reach) ".") notes)))
          ((null kinds) (setq notes (cons (strcat "Phase " tg " has no head within " (ms-cr-m reach) " (right for a dummy phase).") notes)))
          ((vl-string-search " / " ty) (setq notes (cons (strcat "Phase " tg " has different kinds of head: " ty ". Check its letters.") notes))))
    (setq rows (cons (list (if (= tg "") "-" tg) ty
                           (ms-tab-join (mapcar '(lambda (c) (strcat (itoa (cdr c)) " x " (car c))) items) ", ")
                           (ms-tab-join (vl-sort ps 'ms-tag<) ", ")) rows)))
  ;; phases with intergreens but no letter on the drawing
  (if *ms-u64-scope* (setq tags (append tags (ms-ph-letters))))
  (foreach r (ms-ig-results)
    (foreach q (list (car r) (cadr r))
      (if (and (not (member q tags)) (not (member q x2))) (setq x2 (cons q x2)))))
  (if x2 (setq notes (cons (strcat "Phases with intergreens but no letter on the drawing: " (ms-tab-join (vl-sort x2 'ms-tag<) ", ") ".") notes)))
  (list (reverse rows) (reverse notes) (length heads)))

(defun ms-ph-layer () (if (ms-u64-only) (ms-u64-layer "PhaseTable") (ms-getd "PhaseTableLayer" "MS_Phase_Table")))
(defun ms-ph-place (r pt)
  (ms-tab-make pt (ms-tab-height) (ms-ph-layer) (ms-colour (if (ms-u64-only) "Urban64PhaseTableColour" "PhaseTableColour") 7)
               (if (ms-u64-only) "URBAN 64 PHASE AND HEAD ALLOCATION" "PHASE AND HEAD ALLOCATION") '("Phase" "Type" "Signal heads" "Poles")
               (mapcar '(lambda (x) (cons "Item" x)) (car r)) "Mini_Signals_Phases")
  (princ (strcat "\nPhase table: " (itoa (length (vl-remove-if '(lambda (x) (= (car x) "-")) (car r)))) " phases, " (itoa (caddr r)) " heads."))
  (foreach n (cadr r) (princ (strcat "\nCHECK: " n)))
  (ms-tab-csv (if (ms-u64-only) "Urban 64 Phase Table" "Phase Table") (cons '("Phase" "Type" "Signal heads" "Poles") (car r))))
(defun c:MSPhaseTable () (ms-ph-cmd "NOT"))
(defun c:U64MSPhaseTable () (ms-ph-cmd "ONLY"))
(defun ms-ph-cmd (scope / *ms-u64-scope* r pt)
  (oldstuff) (ms-textstyle)
  (setq *ms-u64-scope* (ms-u64-scope scope) r (ms-ph-rows))
  (if (null (car r))
    (princ (strcat "\nNo " (ms-u64-none) " phase letters or signal heads on the drawing. Put a phase letter beside each head with Phase Letter first."
                   (if (ms-u64-only) "" " (Urban 64 heads have their own table.)")))
    (progn
      (setvar "osmode" 0)
      (if (setq pt (getpoint "\nTop left corner of the phase table (it replaces the old one): "))
        (progn
          (ms-tab-erase (ms-ph-layer))
          (ms-ph-place r (ms-2d pt))))))
  (oldback)
  (princ))

;; ---- chamber labels ------------------------------------------------------
;; One text beside each chamber: its number and cover class, "CH1 B125". The
;; schedule reads them, so they can be edited or moved (keep them within 4 m).
(setq *ms-chambers* '(("Mbox" "CH" "Duct chamber") ("Mlbx" "LB" "Loop box") ("MagChamber" "MC" "Magnetometer chamber")))
(defun ms-ch-layer () (ms-getd "ChamberLabelLayer" "MS_Chamber_Labels"))
;; chambers: (base middle state), then their labels: (chamber ref cover entity)
(defun ms-ch-list (inv / s c out f)
  (foreach b inv
    (setq s (ms-sched-split (car b)))
    (if (setq c (vl-some '(lambda (x) (if (= (strcase (car x)) (strcase (car s))) x)) *ms-chambers*))
      (setq f (cond ((= (car c) "Mlbx") 0.3) ((wcmatch (if (cadr s) (cadr s) "") "600 x 450*") 0.25) (T 0.0))
            out (cons (list c (polar (cadr b) (+ (caddr b) (/ pi 2)) (* f (cadddr b))) (if (cadr s) (cadr s) "") b) out))))
  (reverse out))
(defun ms-ch-labels (chs / ss i d s k tx pairs used done out dd)
  (if (setq ss (ms-ss-model (ssget "_X" (list '(0 . "TEXT") (cons 8 (ms-ch-layer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)) i (1+ i) s (vl-string-trim " " (cdr (assoc 1 d))) k (vl-string-search " " s))
        (if (/= s "")
          (setq tx (cons (list (if k (substr s 1 k) s) (ms-2d (cdr (assoc 10 d)))
                               (if k (vl-string-trim " " (substr s (+ k 2))) "") (cdr (assoc -1 d))) tx))))))
  (foreach c chs
    (foreach l tx
      (if (<= (setq dd (distance (cadr c) (cadr l))) (* 4.0 (ms-scale))) (setq pairs (cons (list dd c l) pairs)))))
  (foreach x (vl-sort pairs '(lambda (a b) (< (car a) (car b))))
    (if (and (not (member (cadr x) done)) (not (member (caddr x) used)))
      (setq done (cons (cadr x) done) used (cons (caddr x) used)
            out (cons (list (cadr x) (car (caddr x)) (caddr (caddr x)) (cadddr (caddr x))) out))))
  (setq *ms-ch-refs* (mapcar 'car tx))                         ; every number in use
  out)
;; the next free number for a prefix
(defun ms-ch-next (pre / n)
  (setq n 1)
  (while (member (strcat pre (itoa n)) *ms-ch-refs*) (setq n (1+ n)))
  (setq *ms-ch-refs* (cons (strcat pre (itoa n)) *ms-ch-refs*))
  (strcat pre (itoa n)))
(defun ms-ch-write (c ref cover / h)
  (setq h (* (/ (ms-num "ChamberTextHeight" 400.0) 1000.0) (ms-scale)))
  (ms-layer (ms-ch-layer) (ms-colour "ChamberLabelColour" 3))
  (entmake (list '(0 . "TEXT") (cons 8 (ms-ch-layer))
                 (list 10 (+ (car (cadr c)) (* 0.8 (ms-scale))) (+ (cadr (cadr c)) (* 0.8 (ms-scale))) 0.0)
                 (cons 40 h) (cons 1 (if (= cover "") ref (strcat ref " " cover))) (cons 7 (getvar "textstyle")))))
;; label every chamber that has none, left to right then top to bottom
(defun ms-ch-auto (chs cover / labs n)
  (setq labs (ms-ch-labels chs) n 0)
  (foreach c (vl-sort (vl-remove-if '(lambda (c) (assoc c labs)) chs)
                      '(lambda (a b) (if (equal (car (cadr a)) (car (cadr b)) (* 0.5 (ms-scale))) (> (cadr (cadr a)) (cadr (cadr b)))
                                       (< (car (cadr a)) (car (cadr b))))))
    (ms-ch-write c (ms-ch-next (cadr (car c))) cover) (setq n (1+ n)))
  n)

(defun c:MSChamberLabel (/ chs k cover pt c lab d n)
  (oldstuff) (ms-textstyle)
  (setq chs (ms-ch-list (ms-inv)))
  (if (null chs)
    (princ "\nThere are no chambers on the drawing (duct chambers, loop boxes or magnetometer chambers).")
    (progn
      (initget "A15 B125 C250 D400 E600 F900 Other")
      (setq k (getkword (strcat "\nCover class [A15/B125/C250/D400/E600/F900/Other] <" (ms-getd "ChamberCover" "B125") ">: ")))
      (setq cover (cond ((null k) (ms-getd "ChamberCover" "B125"))
                        ((= k "Other") (getstring T "\nCover to write on the labels: "))
                        (T k)))
      (setvar "osmode" 0)
      (setq n 0)
      (initget "All")
      (while (setq pt (getpoint (strcat "\nPick a chamber with a " cover " cover, or All those without a label [All] <finish>: ")))
        (if (= pt "All")
          (progn (setq k (ms-ch-auto chs cover) n (+ n k)) (princ (strcat "\n" (itoa k) " chamber(s) labelled.")))
          (if (setq c (ms-nearest (ms-2d pt) (mapcar '(lambda (x) (list x (cadr x))) chs) (* 1.5 (ms-scale))))
            (progn
              (setq c (car c) lab (assoc c (ms-ch-labels chs)) n (1+ n))
              (if lab                                    ; keep its number, change the cover
                (progn (setq d (entget (cadddr lab)))
                       (entmod (subst (cons 1 (strcat (cadr lab) " " cover)) (assoc 1 d) d))
                       (princ (strcat "\n" (cadr lab) " changed to " cover ".")))
                (progn (setq k (ms-ch-next (cadr (car c)))) (ms-ch-write c k cover)
                       (princ (strcat "\n" k " " cover ".")))))
            (princ "\nNo chamber there.")))
        (initget "All"))
      (princ (strcat "\nChamber labels: " (itoa n) " written."))))
  (oldback)
  (princ))

;; ---- cable and chamber schedule ------------------------------------------
;; Each duct line is split at the chambers it passes through; a run's ends are
;; the nearest chamber, pole, socket or controller. Cable routes are the
;; shortest way through the ducts from the controller.
(defun ms-cs-m (d / s)
  (setq s (rtos (/ d (ms-scale)) 2 1))
  (strcat s (if (vl-string-search "." s) "" ".0") " m"))        ; always one decimal, whatever DIMZIN is
;; where a chamber sits on a path: (distance along in metres, how far off it in units)
(defun ms-cs-on (path p / q best a l t1 d)
  (foreach v path
    (if q
      (progn
        (setq a (angle (car q) (car v)) l (distance (car q) (car v)) t1 (max 0.0 (min l (ms-cr-along (car q) a p)))
              d (distance p (polar (car q) a t1)))
        (if (or (null best) (< d (cadr best))) (setq best (list (+ (cadr q) (/ t1 (ms-scale))) d)))))
    (setq q v))
  best)
(defun ms-cs-ways (lt / k)
  (setq k (if (and lt (wcmatch (strcase lt) "DUCT?")) (strcase (substr lt 5)) ""))
  (cond ((= k "") "Other linetype") ((= k "1") "1 way") ((wcmatch k "#") (strcat k " ways")) (T (strcat "Duct " k))))

;; nodes: (name point kind chamber-label)
(defun ms-cs-nodes (inv chs labs / out poles n b k i)
  (foreach c chs (setq n (assoc c labs) out (cons (list (if n (cadr n) "?") (cadr c) "Chamber" c) out)))
  (setq poles (ms-poles inv (ms-inv-tags inv "Pole_Number")) i 0)
  (foreach b inv                                          ; Urban 64 has overhead cables, not ducts
    (if (wcmatch (strcase (car b)) "MPOLE-URBAN 64*") (setq poles (vl-remove-if '(lambda (p) (equal (cadr p) (cadr b) 1e-6)) poles))))
  (foreach p poles
    (setq out (cons (list (if (= (car p) "?") (strcat "Unnumbered pole " (itoa (setq i (1+ i)))) (strcat "Pole " (car p))) (cadr p) "Pole" nil) out)))
  (setq i 0 k 0)
  (foreach b inv
    (cond
      ((wcmatch (strcase (car b)) "MCONT-URBAN 64*"))
      ((wcmatch (strcase (car b)) "MCONT*")
       (setq k (1+ k) out (cons (list (if (= k 1) "Controller" (strcat "Controller " (itoa k)))
                                      (polar (cadr b) (+ (caddr b) (/ pi 2)) (* 0.4 (cadddr b))) "Controller" b) out)))
      ((and (wcmatch (strcase (car b)) "MPBX*") (not (ms-nearest (cadr b) poles (* 1.0 (ms-scale)))))
       (setq out (cons (list (strcat "Pole socket " (itoa (setq i (1+ i)))) (cadr b) "Pole" nil) out)))))
  (reverse out))

;; The drawn outline of a controller or chamber symbol at scale 1, from its
;; insertion point: (x0 y0 x1 y1); nil for other blocks
(defun ms-cs-box (name / n)
  (setq n (strcase name))
  (cond ((wcmatch n "MCONT-GENERIC CONTROLLER WITH BT*") '(-0.75 0.0 1.084 1.654))
        ((wcmatch n "MCONT-TELENT LARGE*") '(-0.345 0.0 0.345 0.843))
        ((wcmatch n "MCONT-TELENT SMALL*") '(-0.25 0.0 0.25 0.843))
        ((wcmatch n "MCONT-SIEMENS LARGE*") '(-0.3575 0.0 0.3575 0.773))
        ((wcmatch n "MCONT-SIEMENS SMALL*") '(-0.17 0.0 0.17 0.638))
        ((wcmatch n "MCONT-DYNIQ LARGE*") '(-0.37 0.0 0.37 0.773))
        ((wcmatch n "MCONT-DYNIQ SMALL*") '(-0.345 0.0 0.345 0.723))
        ((wcmatch n "MCONT*") '(-0.75 0.0 0.75 1.654))
        ((wcmatch n "MBOX-600 X 450*TWIN*") '(-0.56 -0.56 0.56 1.06))
        ((wcmatch n "MBOX-600 X 450*") '(-0.5 -0.5 0.5 1.0))
        ((wcmatch n "MBOX*TWIN*") '(-0.56 -0.56 0.56 0.56))
        ((wcmatch n "MBOX*") '(-0.5 -0.5 0.5 0.5))
        ((wcmatch n "MLBX*") '(-0.2 0.0 0.2 0.6))
        ((wcmatch n "MAGCHAMBER*") '(-0.295 -0.295 0.295 0.295))))
;; its corners on the drawing, from its block (name point rotation scale)
(defun ms-cs-rect (b / k p a f)
  (if (and b (setq k (ms-cs-box (car b))))
    (progn
      (setq p (cadr b) a (caddr b) f (abs (cadddr b)))
      (mapcar '(lambda (c) (polar (polar p a (* f (car c))) (+ a (/ pi 2)) (* f (cadr c))))
              (list (list (nth 0 k) (nth 1 k)) (list (nth 2 k) (nth 1 k)) (list (nth 2 k) (nth 3 k)) (list (nth 0 k) (nth 3 k)))))))
(defun ms-cs-segd (p a b / l f)
  (setq l (distance a b))
  (if (< l 1e-9) (distance p a)
    (progn
      (setq f (max 0.0 (min 1.0 (/ (+ (* (- (car p) (car a)) (- (car b) (car a))) (* (- (cadr p) (cadr a)) (- (cadr b) (cadr a))))
                                   (* l l)))))
      (distance p (polar a (angle a b) (* f l))))))
(defun ms-cs-inside (p r / s n ok i a b c)
  (setq n (length r) i 0 ok T)
  (repeat n
    (setq a (nth i r) b (nth (rem (1+ i) n) r) i (1+ i)
          c (- (* (- (car b) (car a)) (- (cadr p) (cadr a))) (* (- (cadr b) (cadr a)) (- (car p) (car a)))))
    (cond ((null s) (setq s (if (>= c 0) 1 -1))) ((< (* s c) -1e-9) (setq ok nil))))
  ok)
;; the gap between two outlines: 0 when they overlap
(defun ms-cs-gap (r1 r2 / d i n)
  (if (or (vl-some '(lambda (p) (ms-cs-inside p r2)) r1) (vl-some '(lambda (p) (ms-cs-inside p r1)) r2))
    0.0
    (progn
      (setq d 1e99)
      (foreach pr (list (list r1 r2) (list r2 r1))
        (setq n (length (cadr pr)) i 0)
        (repeat n
          (foreach p (car pr) (setq d (min d (ms-cs-segd p (nth i (cadr pr)) (nth (rem (1+ i) n) (cadr pr))))))
          (setq i (1+ i))))
      d)))
;; a controller within 1 m of a chamber (outline to outline) is joined to it:
;; its cables go into that chamber. (controller chamber "" 0) for the routes
(defun ms-cs-links (nodes / out r1 r2 lim)
  (setq lim (* (ms-num "ControllerChamberReach" 1.0) (ms-scale)))
  (foreach c nodes
    (if (and (= (caddr c) "Controller") (setq r1 (ms-cs-rect (cadddr c))))
      (foreach h nodes
        (if (and (= (caddr h) "Chamber") (setq r2 (ms-cs-rect (cadddr (cadddr h)))) (<= (ms-cs-gap r1 r2) lim))
          (setq out (cons (list c h "" 0.0) out))))))
  out)

;; runs: (from-node to-node ways length), from and to nil at a loose end
(defun ms-cs-runs (nodes / ss i e d path len reach n1 n2 cuts prev pn on out)
  (setq reach (* (ms-num "DuctReach" 1.5) (ms-scale)))
  (if (setq ss (ms-ss-model (ssget "_X" (list '(-4 . "<OR") '(0 . "LWPOLYLINE") '(0 . "LINE") '(-4 . "OR>")
                                              (cons 8 (ReturnDuctLayer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq e (ssname ss i) d (entget e) i (1+ i) path (ms-ig-path e) len (ms-ig-length path))
        (if (> len 0.05)
          (progn
            (setq n1 (ms-nearest (car (car path)) nodes reach) n2 (ms-nearest (car (last path)) nodes reach) cuts nil)
            (foreach n nodes
              (if (and (= (caddr n) "Chamber") (not (equal n n1)) (not (equal n n2))
                       (setq on (ms-cs-on path (cadr n))) (< (cadr on) (* 0.6 (ms-scale))) (< 0.05 (car on) (- len 0.05)))
                (setq cuts (cons (list (car on) n) cuts))))
            (setq prev 0.0 pn n1)
            (foreach c (append (vl-sort cuts '(lambda (a b) (< (car a) (car b)))) (list (list len n2)))
              (setq out (cons (list pn (cadr c) (ms-cs-ways (cdr (assoc 6 d))) (* (ms-scale) (- (car c) prev))) out)
                    prev (car c) pn (cadr c))))))))
  (reverse out))

;; shortest routes from a node: ((node distance (names on the way)) ...)
(defun ms-cs-routes (start runs / todo done cur a b nd old)
  (setq todo (list (list start 0.0 nil)))
  (while todo
    (setq cur (car todo))
    (foreach x todo (if (< (cadr x) (cadr cur)) (setq cur x)))
    (setq todo (vl-remove cur todo) done (cons cur done))
    (foreach r runs
      (setq a (car r) b (cadr r) nd nil)
      (cond ((and a b (equal a (car cur))) (setq nd b)) ((and a b (equal b (car cur))) (setq nd a)))
      (if (and nd (not (assoc nd done)))
        (progn
          (setq old (assoc nd todo))
          (if (or (null old) (< (+ (cadr cur) (cadddr r)) (cadr old)))
            (setq todo (cons (list nd (+ (cadr cur) (cadddr r))
                                   (if (equal (car cur) start) nil (append (caddr cur) (list (car (car cur))))))
                             (if old (vl-remove old todo) todo))))))))
  (reverse done))

;; rows for the table: (style a b c d e), and the notes to print
(defun ms-cs-rows (/ inv chs labs nodes runs rows n k tot ctls routes best r0 spare notes loose miss ends cov links)
  (setq inv (ms-inv) chs (ms-ch-list inv) labs (ms-ch-labels chs) nodes (ms-cs-nodes inv chs labs) runs (ms-cs-runs nodes))
  (if chs
    (progn
      (setq rows (list (list "Head" "CHAMBER" "Type" "Size" "Cover" "Duct runs")))
      (foreach nd (vl-sort (vl-remove-if-not '(lambda (x) (= (caddr x) "Chamber")) nodes) '(lambda (a b) (ms-tag< (car a) (car b))))
        (setq k 0 cov (caddr (assoc (cadddr nd) labs)))
        (foreach r runs (if (equal (car r) nd) (setq k (1+ k))) (if (equal (cadr r) nd) (setq k (1+ k))))
        (if (= k 0) (setq notes (cons (strcat (car nd) " has no duct to it.") notes)))
        (setq rows (cons (list "Item" (car nd) (caddr (car (cadddr nd))) (caddr (cadddr nd)) (if (or (null cov) (= cov "")) "-" cov) (itoa k)) rows)))))
  (if runs
    (progn
      (setq rows (cons (list "Head" "DUCT RUN" "From" "To" "Ducts" "Length") rows) n 0 tot 0.0 loose 0)
      (foreach r runs
        (setq n (1+ n) tot (+ tot (cadddr r)))
        (if (or (null (car r)) (null (cadr r))) (setq loose (1+ loose)))
        (setq rows (cons (list "Item" (itoa n) (if (car r) (car (car r)) "Loose end") (if (cadr r) (car (cadr r)) "Loose end")
                               (caddr r) (ms-cs-m (cadddr r))) rows)))
      (setq rows (cons (list "Item" "Total" "" "" "" (ms-cs-m tot)) rows))
      (if (> loose 0) (setq notes (cons (strcat (itoa loose) " duct run(s) have a loose end: no chamber, pole or controller within "
                                                (rtos (ms-num "DuctReach" 1.5) 2 1) " m.") notes)))))
  ;; cables: the nearest controller by duct to every pole and detector chamber
  (setq ctls (vl-remove-if-not '(lambda (x) (= (caddr x) "Controller")) nodes) spare (ms-num "CableSpare" 2.0))
  (if (and runs (null ctls)) (setq notes (cons "No controller on the drawing, so no cable lengths." notes)))
  (if (and runs ctls)
    (progn
      (setq links (ms-cs-links nodes))
      (foreach c ctls (setq routes (cons (cons c (ms-cs-routes c (append runs links))) routes)))
      (setq ends (vl-sort (vl-remove-if-not '(lambda (x) (or (= (caddr x) "Pole") (and (= (caddr x) "Chamber") (/= (cadr (car (cadddr x))) "CH")))) nodes)
                          '(lambda (a b) (if (= (caddr a) (caddr b)) (ms-tag< (car a) (car b)) (= (caddr a) "Pole")))) k nil)
      (foreach nd ends
        (setq best nil)
        (foreach rt routes
          (if (and (setq r0 (assoc nd (cdr rt))) (or (null best) (< (cadr r0) (cadr (cadr best))))) (setq best (list (car rt) r0))))
        (if best
          (progn
            (if (null k) (setq k T rows (cons (list "Head" "CABLE TO" "From" "Through" "Duct route" (strcat "Cable (+" (ms-cr-m (* spare (ms-scale))) " each end)")) rows)))
            (setq rows (cons (list "Item" (car nd) (car (car best)) (if (caddr (cadr best)) (ms-tab-join (caddr (cadr best)) ", ") "Direct")
                                   (ms-cs-m (cadr (cadr best))) (ms-cs-m (+ (cadr (cadr best)) (* 2.0 spare (ms-scale))))) rows)))
          (setq miss (cons (car nd) miss))))
      (if miss (setq notes (cons (strcat "No duct route from the controller to: " (ms-tab-join (reverse miss) ", ") ".") notes)))
      (if k (setq notes (append notes (list (strcat "Cable lengths are the duct route plus " (ms-cr-m (* spare (ms-scale))) " at each end; add the height up each pole.")))))))
  (list (reverse rows) (reverse notes) (length chs) (length runs)))

(defun ms-cs-layer () (ms-getd "CableTableLayer" "MS_Cable_Schedule"))
;; number the new chambers, then the table (pt nil: refill the old one)
(defun ms-cs-place (chs pt / r n)
  (setq n (ms-ch-auto chs (ms-getd "ChamberCover" "B125")))
  (if (> n 0) (princ (strcat "\n" (itoa n) " chamber(s) had no label, so they were numbered with a " (ms-getd "ChamberCover" "B125") " cover.")))
  (setq r (ms-cs-rows))
  (if pt (ms-tab-erase (ms-cs-layer)))
  (ms-tab-make pt (ms-tab-height) (ms-cs-layer) (ms-colour "CableTableColour" 7)
               "CABLE AND CHAMBER SCHEDULE" (cdr (car (car r))) (cdr (car r)) "Mini_Signals_Cables")
  (princ (strcat "\nCable and chamber schedule: " (itoa (caddr r)) " chambers, " (itoa (cadddr r)) " duct runs."))
  (foreach x (cadr r) (princ (strcat (if (wcmatch x "Cable lengths*") "\nNOTE: " "\nCHECK: ") x)))
  (ms-tab-csv "Cable and Chamber Schedule" (mapcar 'cdr (car r))))
(defun c:MSCableSchedule (/ chs pt)
  (oldstuff) (ms-textstyle)
  (setq chs (ms-ch-list (ms-inv)))
  (if (and (null chs) (null (ms-cs-runs nil)))
    (princ "\nNo chambers or ducts on the drawing.")
    (progn
      (setvar "osmode" 0)
      (if (setq pt (getpoint "\nTop left corner of the cable and chamber schedule (it replaces the old one): "))
        (ms-cs-place chs (ms-2d pt)))))
  (oldback)
  (princ))

;;; ==========================================================================
;;;  Loop table (MSLoopTable): a row for each loop label, with its distance from
;;;  the stop line, the loop's shape and its width along the lane. The distances
;;;  from the near side and off side are asked for, as the lane's edges can't be
;;;  read from a survey, and can be typed over in the table: MSUpdateTable keeps
;;;  them, the widths and the notes.
;;; ==========================================================================
(setq *ms-lp-heads* '("Loop" "Stop line" "Near side A" "Off side B" "Width C" "Type" "Notes"))
;; the text of an MTEXT without its format codes, a new line as a space
(defun ms-lp-plain (s / i c n out)
  (setq i 1 out "")
  (while (<= i (strlen s))
    (setq c (substr s i 1) n (substr s (1+ i) 1))
    (cond
      ((or (= c "{") (= c "}")))
      ((/= c "\\") (setq out (strcat out c)))
      ((= n "P") (setq out (strcat out " ") i (1+ i)))
      ((member n '("\\" "{" "}")) (setq out (strcat out n) i (1+ i)))
      ((member n '("L" "l" "O" "o" "K" "k" "~")) (setq i (1+ i)))
      (T (while (and (<= i (strlen s)) (/= (substr s i 1) ";")) (setq i (1+ i)))))
    (setq i (1+ i)))
  (vl-string-trim " " out))
;; "AIN1 @77m" -> ("AIN1" "77"); no distance: ("AIN1" "")
(defun ms-lp-read (s / k d i)
  (setq s (ms-lp-plain s) k (vl-string-search "@" s) d "" i 1)
  (if k
    (progn
      (setq d (vl-string-trim " " (substr s (+ k 2))))
      (while (wcmatch (substr d i 1) "#,`.") (setq i (1+ i)))
      (setq d (substr d 1 (1- i)) s (vl-string-trim " " (substr s 1 k)))))
  (list s d))
;; the loop's width along the lane, as text: of its measurements, the one
;; nearest the width that Mini Signals draws that shape
(defun ms-lp-width (pts kind sc / l want a b c d best)
  (if (= (length pts) 8)
    (ms-al-num (/ (distance (nth 1 pts) (nth 2 pts)) sc))
    (if (/= (length pts) 4) ""
      (progn
        (setq a (nth 0 pts) b (nth 1 pts) c (nth 2 pts) d (nth 3 pts))
        (cond
          ((= kind "MOVA loop") (setq want 1.7 l (list (distance a c) (distance b d))))
          ((= kind "Butterfly loop") (setq want 2.0 l (list (distance a b) (distance b c) (distance c d) (distance d a) (distance a c) (distance b d))))
          (T (setq want (if (= kind "Chevron loop") 1.1 1.25)     ; a rectangle is 1.0, or 1.5 from before the standard details were followed
                   l (list (/ (+ (distance a b) (distance c d)) 2) (/ (+ (distance b c) (distance d a)) 2)))))
        (foreach x l
          (setq x (/ x sc))
          (if (or (null best) (< (abs (- x want)) (abs (- best want)))) (setq best x)))
        (ms-al-num best)))))
;; the number a name ends in, or nil
(defun ms-lp-num (s / i)
  (setq i (strlen s))
  (while (and (> i 0) (wcmatch (substr s i 1) "#")) (setq i (1- i)))
  (if (< i (strlen s)) (atoi (substr s (1+ i)))))
;; (rows notes loops): a row is the text of each column. old: the rows of the
;; table being updated; a and b: the distances for a new one
(defun ms-lp-rows (old a b / sc ss i d lbs lab pts kind got none rows notes n nums r o w c types txt miss)
  (setq sc (ms-scale) n 0)
  (if (setq ss (ms-ss-model (ssget "_X" (list '(0 . "TEXT,MTEXT") (cons 8 (ReturnLableLayer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)) i (1+ i)
              lbs (cons (list i (ms-2d (cdr (assoc 10 d))) (ms-lp-read (cdr (assoc 1 d)))) lbs)))))
  (if (setq ss (ms-ss-model (ssget "_X" (list '(0 . "LWPOLYLINE") (cons 8 (ReturnLoopLayer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq pts (ms-loop-pts (ssname ss i)) i (1+ i))       ; nil for a tail
        (if pts
          (progn
            (setq n (1+ n) kind (cond ((= (length pts) 4) (ms-loop-kind pts)) ((= (length pts) 8) "Speed loop pair (SA/SD)") (T "Other shape"))
                  lab nil d nil)
            ;; the label nearest any corner, as the drawing check has it
            (foreach v pts
              (if (setq o (ms-nearest v lbs (* 5.0 sc)))
                (if (or (null d) (< (distance v (cadr o)) d)) (setq lab o d (distance v (cadr o))))))
            (setq w (list kind (ms-lp-width pts kind sc) pts))
            (if lab
              (setq got (if (setq o (assoc lab got)) (subst (append o (list w)) o got) (cons (list lab w) got)))
              (setq none (cons w none))))))))
  (foreach l lbs
    (if (and (/= (car (caddr l)) "") (not (assoc l got)))
      (setq notes (cons (strcat "The label " (car (caddr l)) " has no loop near it.") notes))))
  ;; in the order of the detector numbers, if every loop has one of its own
  (setq nums (mapcar '(lambda (g) (ms-lp-num (car (caddr (car g))))) got) o T)
  (while nums (if (or (null (car nums)) (member (car nums) (cdr nums))) (setq o nil)) (setq nums (cdr nums)))
  (setq got (vl-sort got (if o
                           '(lambda (x y) (< (ms-lp-num (car (caddr (car x)))) (ms-lp-num (car (caddr (car y))))))
                           '(lambda (x y) (ms-tag< (car (caddr (car x))) (car (caddr (car y))))))))
  (setq got (append got (mapcar '(lambda (w) (list '(0 nil ("?" "")) w)) (reverse none))))
  (setq *ms-lp-got* got)                ; Controller Forms reads it too
  (if none (setq notes (cons (strcat (itoa (length none)) " loop(s) have no label within " (ms-cr-m (* 5.0 sc)) ": shown as ?.") notes)))
  (foreach g got
    (setq lab (caddr (car g)) types nil)
    (foreach w (cdr g)
      (setq txt (if (wcmatch (car w) "* loop") (substr (car w) 1 (- (strlen (car w)) 5)) (car w)))
      (setq types (if (setq o (assoc txt types)) (subst (cons txt (1+ (cdr o))) o types) (append types (list (cons txt 1))))))
    (setq txt (ms-tab-join (mapcar '(lambda (x) (strcat (if (> (cdr x) 1) (strcat (itoa (cdr x)) " x ") "") (car x))) types) ", ")
          w (cadr (cadr g)) o (if (/= (car lab) "?") (assoc (car lab) old)))
    (setq r (if o
              (list (car lab) (if (= (cadr lab) "") (ms-lp-cell o 1) (cadr lab)) (ms-lp-cell o 2) (ms-lp-cell o 3)
                    (if (= (setq c (ms-lp-cell o 4)) "") w c) txt (ms-lp-cell o 6))
              (list (car lab) (cadr lab) a b w txt "")))
    (if (= (cadr r) "") (setq miss (cons (car lab) miss)))
    (if (and (/= w "") (> (abs (- (atof (nth 4 r)) (atof w))) 0.1))
      (setq notes (cons (strcat (car lab) ": the table says " (nth 4 r) " m wide, but the loop is drawn " w " m wide.") notes)))
    (setq rows (cons r rows)))
  (if miss (setq notes (cons (strcat "No distance on the label of: " (ms-tab-join (reverse miss) ", ") ".") notes)))
  (list (reverse rows) (reverse notes) n))
(defun ms-lp-cell (r i) (if (nth i r) (vl-string-trim " " (nth i r)) ""))

(defun ms-lp-layer () (ms-getd "LoopTableLayer" "MS_Loop_Table"))
(defun ms-lp-place (r pt)
  (ms-tab-make pt (ms-tab-height) (ms-lp-layer) (ms-colour "LoopTableColour" 7)
               "LOOP TABLE (DISTANCES IN METRES)" *ms-lp-heads* (mapcar '(lambda (x) (cons "Item" x)) (car r)) "Mini_Signals_Loops")
  (princ (strcat "\nLoop table: " (itoa (length (car r))) " rows, " (itoa (caddr r)) " loops."))
  (foreach n (cadr r) (princ (strcat "\nCHECK: " n)))
  (ms-tab-csv "Loop Table" (cons *ms-lp-heads* (car r))))
;; The standard details that can go under the table: option, file and block name,
;; and how far it reaches left, right and down from its insertion point (up is 10.4)
(setq *ms-lp-details* '(("MOVA" "Loop - MOVA" 18.3 13.0 44.9) ("Stopline" "Loop - Stop Line" 12.4 15.1 34.9)))
(defun ms-lp-inserts (/ ss i e l d p out xs ys)       ; the details with the last table, and their box
  (if (setq ss (ms-ss-model (ssget "_X" (list '(0 . "INSERT,LWPOLYLINE") (cons 8 (ms-lp-layer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq e (ssname ss i) i (1+ i) d (entget e))
        (if (= (cdr (assoc 0 d)) "INSERT")
          (if (vl-some '(lambda (x) (= (strcase (cadr x)) (strcase (cdr (assoc 2 d))))) *ms-lp-details*)
            (setq out (cons e out) p (cons (cdr (assoc 10 d)) p)))
          (setq l (cons e l))))))
  (foreach e l                               ; the box is the rectangle round a detail
    (setq d (ms-pline-pts e) xs (mapcar 'car d) ys (mapcar 'cadr d))
    (if (and (= (length d) 4)
             (vl-some '(lambda (q) (and (< (apply 'min xs) (car q) (apply 'max xs)) (< (apply 'min ys) (cadr q) (apply 'max ys)))) p))
      (setq out (cons e out))))
  out)
(defun ms-lp-table (/ ss)                   ; the last table: ssget can't look for a table by its layer
  (if (tblsearch "LAYER" (ms-lp-layer))
    (progn
      (ms-run-script (list "select {\"clear\":true}" (strcat "qselect {\"type\":\"Table\",\"layer\":" (ms-json (ms-lp-layer)) "}")))
      (setq ss (ssget "_I"))
      (ms-run-script (list "select {\"clear\":true}"))
      (if ss (ssname ss 0)))))
;; the height of a table of n loops, each on one line
(defun ms-lp-height (n) (* (ms-tab-height) (+ (/ 44.0 15.0) 2.0 (* 2.0 n))))
;; the details in show, side by side in a box joined to the bottom of a table of
;; n rows and tw wide; returns them and the box
(defun ms-lp-place-details (show pt n tw / h k g x y w f l dn out)
  (setq h (ms-tab-height) k (* (ms-scale) (/ (ms-num "LoopDetailSize" 35.0) 100.0)) g (* 2.0 h)
        y (- (cadr pt) (ms-lp-height n)) w (- g) dn 0.0)
  (foreach d *ms-lp-details*
    (if (member (car d) show)
      (progn
        (setq f (ms-path (strcat "StandardDetails/" (cadr d) ".dwg")))
        (if (or (tblsearch "BLOCK" (cadr d)) (findfile f))
          (setq l (append l (list (cons (if (tblsearch "BLOCK" (cadr d)) (cadr d) f) d)))
                w (+ w g (* k (+ (nth 2 d) (nth 3 d)))) dn (max dn (* k (nth 4 d))))
          (princ (strcat "\nCHECK: the standard detail " (cadr d) " is missing from StandardDetails."))))))
  (if l
    (progn
      (setq tw (max tw (+ w g g)) x (+ (car pt) (/ (- tw w) 2.0)) f (- y g (* 10.4 k)))
      (ms-layer (ms-lp-layer) (ms-colour "LoopTableColour" 7))
      (setvar "attreq" 0)
      (foreach d l
        (setq x (+ x (* k (nth 3 d))))
        (command "-insert" (car d) (list x f) k k 0)
        (setq out (cons (entlast) out) x (+ x (* k (nth 4 d)) g)))
      (setq x (car pt) dn (- f dn g)
            out (cons (ms-pline (list (list x y) (list (+ x tw) y) (list (+ x tw) dn) (list x dn)) 0.0 T) out))))
  out)
(defun ms-lp-opt (key) (cdr (assoc key *ms-lp-o*)))
(defun c:MSLoopTable (/ r a b pt tbl keep show d ents)
  (oldstuff) (ms-textstyle) (ms-abs-angles)
  (setq *ms-lp-o* *MS-LP-OPTS* *MS-LP-OPTS* nil r (ms-lp-rows nil "" ""))
  (if (null (car r))
    (princ "\nNo loops on the drawing.")
    (progn
      (setvar "osmode" 0)
      (setq tbl (ms-lp-table))
      (if *ms-lp-o*                          ; from the window
        (setq show (append (if (= (ms-lp-opt "mova") "Yes") '("MOVA")) (if (= (ms-lp-opt "stopline") "Yes") '("Stopline")))
              keep (and tbl (= (ms-lp-opt "keep") "Yes")) a (ms-lp-opt "a") b (ms-lp-opt "b"))
        (progn
          (initget "Both MOVA Stopline None")
          (setq show (getkword "\nStandard details to show under the table [Both/MOVA/Stopline/None] <Both>: "))
          (setq show (cond ((or (null show) (= show "Both")) '("MOVA" "Stopline")) ((= show "None") nil) (T (list show))))
          (if tbl
            (progn (initget "Yes No")
                   (setq keep (/= "No" (getkword "\nKeep the A, B, width and notes typed in the old table [Yes/No] <Yes>: ")))))
          (if (not keep)
            (setq a (ms-lp-ask "near side to the loops (A)" "0.3") b (ms-lp-ask "off side to the loops (B)" "0.5")))))
      (if (setq pt (getpoint "\nTop left corner of the loop table (it replaces the old one): "))
        (progn
          (setq pt (ms-2d pt))
          (if keep (setq d (ms-up-read tbl)))
          (setq r (if d (ms-lp-rows (cddr (nth 5 d)) (if a a "") (if b b "")) (ms-lp-rows nil (if a a "") (if b b ""))))
          (foreach e (ms-lp-inserts) (entdel e))
          (ms-tab-erase (ms-lp-layer))
          (ms-lp-place r pt)
          (setq tbl (entlast) tbl (if (= (cdr (assoc 0 (entget tbl))) "") tbl)      ; a table has no type in Lisp
                ents (ms-lp-place-details show pt (length (car r)) *ms-tab-w*))
          ;; one group, so the table, its details and their box move together
          (if (and tbl ents)
            (ms-run-script
              (list (strcat "group {\"handles\":[" (ms-tab-join (mapcar '(lambda (e) (ms-json (ms-ent-handle e))) (cons tbl ents)) ",") "]}")
                    "select {\"clear\":true}")))))))
  (oldback)
  (princ))
(defun ms-lp-ask (what def / s)
  (setq s (getstring (strcat "\nDistance from the " what " in metres, or - for blank <" def " as the standard details>: ")))
  (cond ((= s "") def) ((= s "-") "") (T s)))
;; MSUpdateTable: the details keep their place under a table that has gained or lost rows
(defun ms-lp-shift (rows / dy)
  (setq dy (- (ms-lp-height rows) (ms-lp-height (- (cadr *ms-tab-into*) 2))))
  (if (not (equal dy 0.0 1e-6))
    (foreach e (ms-lp-inserts)
      (entmod (mapcar '(lambda (x) (if (= (car x) 10) (append (list 10 (cadr x) (- (caddr x) dy)) (cdddr x)) x)) (entget e))))))

;;; ==========================================================================
;;;  Drawing check: the problems Mini Signals can find, written to
;;;  CADCraft/ms-check.csv for the Mini Signals window to list. Nothing is drawn.
;;; ==========================================================================
(defun ms-chk-add (sev area msg p)
  (setq *ms-chk* (cons (list sev area msg (if p (rtos (car p) 2 3) "") (if p (rtos (cadr p) 2 3) "")) *ms-chk*)))
(defun ms-chk-run (/ arms l inv letters nums poles heads k b x hp reach sc seen dup chs labs nodes runs ss i e d path
                     p reachd n f lps lbs ph r ig used)
  (setq *ms-chk* nil sc (ms-scale) inv (ms-inv) reach (* (ms-num "PhaseReach" 5.0) sc)
        letters (ms-inv-tags inv "Phase_Letter") nums (ms-inv-tags inv "Pole_Number")
        poles (ms-poles inv nums) arms (ms-arms inv))
  (if (/= (getvar "insunits") 6) (ms-chk-add "Warning" "Drawing" "The drawing units are not metres (INSUNITS is not 6)." nil))
  ;; --- signal heads, poles and phase letters ---
  (foreach b inv
    (if (setq k (ms-ph-kind (car b)))
      (progn
        (setq f (cond ((member (car k) '("Primary" "Secondary" "Wig wag")) 3.4) ((= (car k) "Low level") 1.6)
                      ((wcmatch (strcase (cadr k)) "FAR*") 3.0) (T 1.4))
              hp (polar (cadr b) (+ (caddr b) (/ pi 2)) (* f (cadddr b)))
              x (vl-string-trim " " (strcat (if (= (car k) "") "" (strcat (car k) ", ")) (if (= (cadr k) "F Green") "full green" (cadr k)) (if (member (caddr k) '("Traffic" "")) "" (strcat ", " (caddr k))))))
        (setq heads (cons hp heads))
        (setq l (ms-nearest hp letters reach)
              x (strcat x (if l (strcat ", phase " (car l)) "")))
        (if (not (or (ms-nearest (cadr b) poles (* 1.5 sc))
                     (vl-some '(lambda (a) (<= (ms-seg-dist (cadr b) (car a) (cadr a)) (* 1.5 sc))) arms)
                     (vl-some '(lambda (q) (and (wcmatch (strcase (car q)) "LAMP COLUMN-*") (<= (distance (cadr b) (cadr q)) (* 1.5 sc)))) inv)))
          (ms-chk-add "Error" "Signals" (strcat "Signal head (" x ") has no pole, mast arm or lamp column within " (ms-cr-m (* 1.5 sc)) ".") (cadr b)))
        (if (not l)
          (ms-chk-add "Warning" "Signals" (strcat "Signal head (" x ") has no phase letter within " (ms-cr-m reach) ".") (cadr b))))))
  (foreach q poles
    (if (= (car q) "?") (ms-chk-add "Warning" "Signals" "Pole with no pole number." (cadr q))
      (if (member (car q) seen) (setq dup (ms-tab-in (car q) dup)) (setq seen (cons (car q) seen)))))
  (foreach q dup
    (foreach p poles (if (= (car p) q) (ms-chk-add "Error" "Signals" (strcat "Pole number " q " is used more than once.") (cadr p)))))
  (foreach n nums
    (if (not (vl-some '(lambda (q) (if (and (= (car q) (car n)) (<= (distance (cadr q) (cadr n)) (* 5.0 sc))) q)) poles))
      (ms-chk-add "Warning" "Signals" (strcat "Pole number " (car n) " has no pole within " (ms-cr-m (* 5.0 sc)) ".") (cadr n))))
  (foreach l letters
    (if (not (ms-nearest (cadr l) (mapcar '(lambda (h) (list 0 h)) heads) reach))
      (ms-chk-add "Info" "Signals" (strcat "Phase " (car l) " has no head within " (ms-cr-m reach) " (right for a dummy phase).") (cadr l))))
  (setq ph (ms-ph-rows))
  (foreach n (cadr ph)
    (if (or (vl-string-search "different kinds" n) (vl-string-search "intergreens but no letter" n))
      (ms-chk-add "Warning" "Phases" n nil)))
  ;; phases on the drawing with no intergreens, once some have been worked out
  (if (setq ig (ms-ig-results))
    (progn
      (foreach r ig (setq used (ms-tab-in (car r) (ms-tab-in (cadr r) used))))
      (foreach l letters
        (if (not (member (car l) used))
          (ms-chk-add "Info" "Phases" (strcat "Phase " (car l) " has no intergreens worked out.") (cadr l))))))
  ;; --- chambers, ducts and the controller ---
  (setq chs (ms-ch-list inv) labs (ms-ch-labels chs) nodes (ms-cs-nodes inv chs labs) runs (ms-cs-runs nodes)
        reachd (* (ms-num "DuctReach" 1.5) sc))
  (foreach c chs
    (if (not (assoc c labs)) (ms-chk-add "Warning" "Ducts" "Chamber with no label (Cable Schedule numbers it)." (cadr c))))
  (foreach nd nodes
    (if (and (= (caddr nd) "Chamber") runs
             (not (vl-some '(lambda (r) (or (equal (car r) nd) (equal (cadr r) nd))) runs)))
      (ms-chk-add "Warning" "Ducts" (if (= (car nd) "?") "A chamber has no duct to it." (strcat (car nd) " has no duct to it.")) (cadr nd))))
  (if (setq ss (ms-ss-model (ssget "_X" (list '(-4 . "<OR") '(0 . "LWPOLYLINE") '(0 . "LINE") '(-4 . "OR>")
                                              (cons 8 (ReturnDuctLayer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq e (ssname ss i) i (1+ i) path (ms-ig-path e))
        (if (> (ms-ig-length path) 0.05)
          (foreach p (list (car (car path)) (car (last path)))
            (if (not (ms-nearest p nodes reachd))
              (ms-chk-add "Warning" "Ducts" (strcat "Duct run with a loose end: no chamber, pole or controller within "
                                                    (ms-cr-m reachd) ".") p)))))))
  (foreach n (cadr (ms-cs-rows))
    (if (or (vl-string-search "No duct route" n) (vl-string-search "No controller" n))
      (ms-chk-add "Error" "Ducts" n nil)))
  (if (and poles (not (vl-some '(lambda (x) (= (caddr x) "Controller")) nodes)) (not runs))
    (ms-chk-add "Error" "Ducts" "There are poles but no controller on the drawing." nil))
  ;; --- loops and their labels ---
  (if (setq ss (ssget "_X" (list '(0 . "TEXT,MTEXT") (cons 8 (ReturnLableLayer)))))
    (progn (setq i 0)
      (repeat (sslength ss) (setq lbs (cons (list 0 (ms-2d (cdr (assoc 10 (entget (ssname ss i)))))) lbs) i (1+ i)))))
  (if (setq ss (ms-ss-model (ssget "_X" (list '(0 . "LWPOLYLINE") (cons 8 (ReturnLoopLayer))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq lps (ms-loop-pts (ssname ss i)) i (1+ i))       ; nil for a tail, which needs no label
        (if lps (setq p (list (/ (apply '+ (mapcar 'car lps)) (length lps)) (/ (apply '+ (mapcar 'cadr lps)) (length lps)))))
        (if (and lps
                 (not (vl-some '(lambda (v) (ms-nearest (ms-2d v) lbs (* 5.0 sc))) lps)))
          (ms-chk-add "Warning" "Loops" (strcat "Detector loop with no label within " (ms-cr-m (* 5.0 sc)) ".") p)))))
  (setq *ms-chk* (reverse *ms-chk*))
  (ms-chk-write)
  (length *ms-chk*))
(defun ms-chk-write (/ f)
  (if (setq f (open (ms-path "CADCraft/ms-check.csv") "w"))
    (progn
      (write-line "Severity,Area,Issue,X,Y" f)
      (foreach r *ms-chk* (write-line (ms-tab-join (mapcar 'ms-csv-field r) ",") f))
      (close f))))
(defun c:MSDrawingCheck (/ n)
  (setq n (ms-chk-run))
  (princ (strcat "\nDrawing check: " (itoa n) " issue(s) found; they are listed in Mini Signals."))
  (princ))

;;; ==========================================================================
;;;  Quantities: what the drawing holds, measured for the Quantities and Cost
;;;  window, which reads CADCraft/ms-quantities.csv. Nothing is drawn.
;;;  The equipment, ducts, loops and signs are those of the equipment schedule;
;;;  the road markings, paving, kerbs, cones and cables are added here.
;;; ==========================================================================
;; the marking blocks (T_Lines): base name, order, description
(setq *ms-qty-lines* '(
  ("Marw" 50 "Lane arrow, 4 m") ("M6arw" 51 "Lane arrow, 6 m") ("M9arw" 52 "Lane arrow, 9 m")
  ("Mmerg" 53 "Deflection arrow") ("Mdea" 54 "Divide arrow") ("Mturn" 55 "Turn arrow")
  ("Mcyclearw" 56 "Cycle lane arrow") ("Mgw" 57 "Give way triangle") ("Mbike" 58 "Cycle symbol")
  ("Mhump" 59 "Road hump triangle") ("Mkeepapart" 60 "Keep apart chevron") ("Mslow" 61 "SLOW marking")
  ("Mkeepclear" 62 "KEEP CLEAR marking") ("Mlook" 63 "LOOK RIGHT or LEFT marking") ("Mend" 64 "END marking")
  ("Mcycleslow" 65 "Cycle SLOW marking") ("Mspeed" 66 "Speed limit roundel") ("Mbusstop" 67 "BUS STOP legend")))
;; blocks the equipment schedule leaves out: name, section, order, description
(setq *ms-qty-other* '(
  ("Msc" "Signal equipment" 42 "Solar cell") ("Temporary Base" "Traffic management equipment" 10 "Temporary pole base")
  ("Cone" "Traffic management equipment" 20 "Traffic cone") ("Traffic Barrier" "Traffic management equipment" 21 "Traffic barrier")))

;; add q to the row (section order item type unit), or start it; info "Y": it
;; measures again what other rows count
(defun ms-qty-add (sec ord item type q unit info / k r)
  (setq k (list sec ord item type unit info))
  (if (setq r (assoc k *ms-qty*))
    (setq *ms-qty* (subst (cons k (+ (cdr r) q)) r *ms-qty*))
    (setq *ms-qty* (cons (cons k q) *ms-qty*))))

(defun ms-qty-mm (x) (itoa (fix (+ 0.5 (* 1000.0 x)))))
;; the painted length of a broken line len long
(defun ms-qty-painted (len mark rep / n)
  (setq n (fix (/ (+ len 0.001) rep)))
  (+ (* n mark) (min mark (max 0.0 (- len (* n rep))))))

;; one line of the lining layer; f: drawing units to metres
(defun ms-qty-line (e d f / len w lt col r cn area)
  (setq len (* f (ms-curve-length e))
        w (cond ((cdr (assoc 43 d))) ((cdr (assoc 40 d))) (T 0.0)) w (* f w)
        lt (strcase (cond ((ms-ltype-of e)) (T "Continuous"))) col (cdr (assoc 62 d))
        cn (cond ((= col (ReturnYellowColour)) "yellow") ((= col (ReturnRedColour)) "red") (T "white")))
  (cond
    ((< len 1e-6))
    ((= lt "STUDS") (ms-qty-add "Road markings" 40 "Crossing studs" "" (1+ (fix (/ (+ len 0.001) 0.6))) "No." ""))
    ((= lt "TRAM2") (ms-qty-add "Road markings" 41 "Tram studs" "" (1+ (fix (/ (+ len 0.001) 2.0))) "No." ""))
    ((wcmatch lt "RIB*") (ms-qty-add "Road markings" 30 "Raised ribs on an edge line" (strcat (substr lt 4) " mm apart") len "m" ""))
    ((< w 1e-6) (setq *ms-qty-thin* (1+ *ms-qty-thin*)))
    ((and (member col '(96 14)) (= cn "white"))        ; as ms-asl-fill draws it
     (ms-qty-add "Surfacing and kerbs" 10 "Coloured surfacing" (if (= col 96) "Green" "Red") (* len w) "m2" ""))
    (T
     (setq r (assoc lt *ms-lt-pat*) area (* w (if r (ms-qty-painted len (cadr r) (caddr r)) len)))
     (if r
       (ms-qty-add "Road markings" 20 (strcat "Broken line, " (ms-qty-mm (cadr r)) " mark " (ms-qty-mm (- (caddr r) (cadr r))) " gap")
                   (strcat (ms-qty-mm w) " mm wide, " cn) len "m" "")
       (ms-qty-add "Road markings" 10 "Solid line" (strcat (ms-qty-mm w) " mm wide, " cn) len "m" ""))
     (ms-qty-add "Road markings" 90 "Painted area of the lines" (strcat (strcase (substr cn 1 1)) (substr cn 2)) area "m2" "Y"))))

;; a kerb outline of ms-cr-line: the lowered kerb ends where it started, a
;; dropper ends on the far end of its first side; the ramp lines do neither
(defun ms-qty-kerb (e f / pts z k)
  (setq pts (ms-pline-pts e) z (last pts))
  (if (> (length pts) 4)
    (cond
      ((equal z (car pts) 1e-6)
       (ms-qty-add "Surfacing and kerbs" 30 "Lowered kerb" "" (/ (* f f (abs (ms-yb-area pts))) 0.125) "m" ""))
      ((vl-some '(lambda (p) (equal p z 1e-6)) (cdr (reverse (cdr (reverse pts)))))
       (ms-qty-add "Surfacing and kerbs" 31 "Dropper kerb" "" 1 "No." "")))))

(defun ms-qty-ent (e f / d ly ty)
  (setq d (entget e) ty (cdr (assoc 0 d)) ly (strcase (cdr (assoc 8 d))))
  (cond
    ((= ly (strcase (ReturnLiningLayer)))
     (cond
       ((member ty '("LWPOLYLINE" "LINE" "ARC")) (ms-qty-line e d f))
       ((= ty "TEXT")
        (ms-qty-add "Road markings" 70 "Letters and figures" (strcat (ms-qty-mm (* f (cdr (assoc 40 d)))) " mm high")
                    (strlen (vl-list->string (vl-remove 32 (vl-string->list (cdr (assoc 1 d)))))) "No." ""))))
    ((/= ty "LWPOLYLINE"))
    ((= ly (strcase (ms-getd "TactileLayer" "MS_TactilePaving")))
     (if (= 1 (logand 1 (cdr (assoc 70 d))))
       (ms-qty-add "Surfacing and kerbs" 20 "Tactile paving" "" (* f f (abs (ms-yb-area (ms-pline-pts e)))) "m2" "")))
    ((= ly (strcase (ms-getd "DroppedKerbLayer" "MS_DroppedKerb"))) (ms-qty-kerb e f))
    ((= ly (strcase (ReturnLoopLayer)))
     (if (ms-loop-pts e)
       (ms-qty-add "Detector loops" 90 "Loop slot, once round each loop" "" (* f (ms-curve-length e)) "m" "Y")))))

;; the lines inside a combined block (the zig-zags can be one)
(defun ms-qty-walk (n f depth / b e d)
  (if (and (< depth 10) (setq b (tblsearch "BLOCK" n)))
    (progn
      (setq e (cdr (assoc -2 b)))
      (while e
        (setq d (entget e))
        (if (= (cdr (assoc 0 d)) "INSERT")
          (if (wcmatch (strcase (cdr (assoc 2 d))) "MS-*") (ms-qty-walk (cdr (assoc 2 d)) (* f (abs (cdr (assoc 41 d)))) (1+ depth)))
          (ms-qty-ent e f))
        (setq e (entnext e))))))

(setq *ms-qty-signs* "MS-FLAG-*,MS-STACK-*,MS-ROUTE-*,MS-LANE-*,MS-MAP-*,MS-GANTRY-*,MS-DIVERSION-*,MS-SIGN-*")
;; "NOT": everything but the Urban 64 equipment; "ONLY": nothing but it
(defun ms-qty-for (scope / *ms-u64-scope*) (setq *ms-u64-scope* (ms-u64-scope scope)) (ms-qty-run))
(defun ms-qty-run (/ sc ss i d n b x signs notes f cab r)
  (setq sc (ms-scale) *ms-qty* nil *ms-qty-thin* 0)
  ;; the equipment schedule's rows; its total of the ducts is a second measure
  (foreach r (ms-sched-rows)
    (ms-qty-add (car r) (cadr r) (caddr r) (cadddr r) (nth 4 r) (nth 5 r) (if (wcmatch (caddr r) "Total duct*") "Y" "")))
  ;; the blocks it leaves out
  (foreach nc *ms-sched-n*
    (setq n (car nc) b (ms-sched-split n))
    (cond
      ((setq x (assoc n *ms-qty-other*)) (ms-qty-add (cadr x) (caddr x) (cadddr x) "" (cdr nc) "No." ""))
      ((setq x (assoc (car b) *ms-qty-lines*))
       (ms-qty-add "Road markings" (cadr x) (caddr x) (if (cadr b) (cadr b) "") (cdr nc) "No." ""))))
  ;; lines, paving and kerbs, in model space
  (if (and (not (ms-u64-only))
           (setq ss (ms-ss-model (ssget "_X" (list '(-4 . "<OR") (cons 8 (ReturnLiningLayer)) (cons 8 (ReturnLoopLayer))
                                                   (cons 8 (ms-getd "TactileLayer" "MS_TactilePaving"))
                                                   (cons 8 (ms-getd "DroppedKerbLayer" "MS_DroppedKerb")) '(-4 . "OR>"))))))
    (progn (setq i 0)
      (repeat (sslength ss) (ms-qty-ent (ssname ss i) (/ 1.0 sc)) (setq i (1+ i)))))
  (if (and (not (ms-u64-only)) (setq ss (ms-ss-model (ssget "_X" '((0 . "INSERT") (2 . "MS-*"))))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq d (entget (ssname ss i)) i (1+ i) n (cdr (assoc 2 d)))
        (if (wcmatch (strcase n) *ms-qty-signs*)
          (setq signs (if (setq x (assoc n signs)) (subst (cons n (1+ (cdr x))) x signs) (cons (cons n 1) signs)))
          (ms-qty-walk n (/ (abs (cdr (assoc 41 d))) sc) 0)))))
  (if (> *ms-qty-thin* 0)
    (setq notes (list (strcat (itoa *ms-qty-thin*) " line(s) with no width on the lining layer are not counted (kerbs, for example)."))))
  ;; cables, by the duct route, from the cable schedule's rows
  (setq x (if (not (ms-u64-only)) (ms-cs-rows)) cab nil)
  (foreach r (car x)
    (cond ((= (car r) "Head") (setq cab (= (cadr r) "CABLE TO")))
          (cab (ms-qty-add "Ducting" 30 "Cable from the controller" (if (wcmatch (strcase (cadr r)) "*POLE*") "To poles" "To loop boxes")
                           (atof (last r)) "m" ""))))
  (foreach n (cadr x)
    (if (or (wcmatch n "No duct route*,No controller*") (vl-string-search "loose end" n)) (setq notes (append notes (list n)))))
  (if (setq f (open (ms-path "CADCraft/ms-quantities.csv") "w"))
    (progn
      (write-line (strcat "Drawing," (ms-csv-field (getvar "dwgname"))) f)
      ;; no folder for a drawing not saved yet: its name will be used again
      (write-line (strcat "Folder," (if (= (getvar "dwgtitled") 0) "" (ms-csv-field (getvar "dwgprefix")))) f)
      (foreach r (reverse *ms-qty*)
        (setq x (car r))
        (write-line (ms-tab-join (list "Qty" (ms-csv-field (car x)) (itoa (cadr x)) (ms-csv-field (caddr x)) (ms-csv-field (cadddr x))
                                       (rtos (float (cdr r)) 2 3) (nth 4 x) (nth 5 x)) ",") f))
      (foreach s signs (write-line (strcat "Sign," (ms-csv-field (car s)) "," (itoa (cdr s))) f))
      (foreach n notes (write-line (strcat "Note," (ms-csv-field n)) f))
      (close f)))
  (length *ms-qty*))
(defun c:MSQuantities () (ms-qty-cmd "NOT" ""))
(defun c:U64MSQuantities () (ms-qty-cmd "ONLY" "Urban 64 "))
(defun ms-qty-cmd (scope what)
  (princ (strcat "\n" what "Quantities: " (itoa (ms-qty-for scope)) " line(s) measured; press " what "Quantities and Cost in Mini Signals to see them with your rates."))
  (princ))

;;; ==========================================================================
;;;  MSUpdateTable: work the selected table out again and refill it where it is
;;; ==========================================================================
;; what a table is, from its heading row: (entity rows columns title kind).
;; Lisp can't read a table, so CADCraft exports it to a file first.
(defun ms-up-read (e / path f l q recs kind hd)
  (setq path (ms-path "CADCraft/ms-table.csv"))
  (if (setq f (open path "w")) (progn (write-line "" f) (close f)))
  (ms-run-script (list (strcat "tableexport {\"handle\":" (ms-json (ms-ent-handle e)) ",\"path\":" (ms-json path) "}")))
  (if (setq f (open path "r"))
    (progn
      (while (setq l (read-line f))
        (setq q (if q (strcat q "\\P" l) l))            ; a cell with more than one line of text
        (if (= 0 (rem (ms-up-quotes q) 2)) (setq recs (cons (ms-csv-split q) recs) q nil)))
      (close f)))
  (setq recs (reverse recs) hd (mapcar 'strcase (cadr recs)))
  (setq kind (cond ((and (= (car hd) "PHASE") (= (cadr hd) "TYPE")) "Phase")
                   ((and (= (car hd) "ITEM") (= (caddr hd) "QTY")) "Equipment")
                   ((or (= (car hd) "CHAMBER") (= (car hd) "DUCT RUN")) "Cable")
                   ((and (= (car hd) "LOOP") (= (cadr hd) "STOP LINE")) "Loops")
                   ((= (car hd) "FROM/TO") "Intergreen")
                   ((and (= (car hd) "SYMBOL") (= (cadr hd) "DESCRIPTION")) "Key")))
  (if kind (list e (length recs) (length (car recs)) (car (car recs)) kind recs)))
(defun ms-up-quotes (s / i n)
  (setq i 1 n 0)
  (while (<= i (strlen s)) (if (= (substr s i 1) "\"") (setq n (1+ n))) (setq i (1+ i)))
  n)

(defun ms-up-one (e / *ms-tab-into* *ms-u64-scope* d r chs lay)
  (setq d (ms-up-read e) lay (cdr (assoc 8 (entget e))) lay (if lay (strcase lay) ""))
  ;; an Urban 64 schedule or phase table is known by its layer, or its title if it has been moved off it
  (if (and d (member (nth 4 d) '("Phase" "Equipment")))
    (setq *ms-u64-scope*
      (ms-u64-scope (if (or (= lay (strcase (ms-u64-layer (if (= (nth 4 d) "Phase") "PhaseTable" "Schedule"))))
                            (wcmatch (strcase (cadddr d)) "*URBAN 64*")) "ONLY" "NOT"))))
  (cond
    ((null d) (princ "\nThat is not a Mini Signals table (or its heading row has been changed), so it was left alone."))
    ((= (nth 4 d) "Phase")
     (setq r (ms-ph-rows))
     (if (car r) (progn (setq *ms-tab-into* d) (ms-ph-place r nil) T)
       (princ (strcat "\nNo " (ms-u64-none) " phase letters or signal heads on the drawing now, so the table was left alone."))))
    ((= (nth 4 d) "Equipment")
     (setq r (ms-sched-rows))
     (if r (progn (setq *ms-tab-into* d) (ms-sched-place r nil) T)
       (princ (strcat "\nNo " (ms-u64-none) " equipment on the drawing now, so the table was left alone."))))
    ((= (nth 4 d) "Cable")
     (setq chs (ms-ch-list (ms-inv)))
     (if (or chs (ms-cs-runs nil)) (progn (setq *ms-tab-into* d) (ms-cs-place chs nil) T)
       (princ "\nNo chambers or ducts on the drawing now, so the table was left alone.")))
    ((= (nth 4 d) "Loops")
     (setq r (ms-lp-rows (cddr (nth 5 d)) "" ""))
     (if (car r) (progn (setq *ms-tab-into* d) (ms-lp-place r nil) (ms-lp-shift (length (car r))) T)
       (princ "\nNo loops on the drawing now, so the table was left alone.")))
    ((= (nth 4 d) "Key") (ms-key-update d))
    ((= (nth 4 d) "Intergreen")
     (if (ms-ig-results) (progn (setq *ms-tab-into* d) (ms-ig-matrix nil) T)
       (princ "\nNo intergreens on the drawing now, so the table was left alone.")))))

(defun c:MSUpdateTable (/ ss i es e n)
  ;; tables selected beforehand, or ask
  (if (setq ss (ssget "_I"))
    (progn (setq i 0)
      (repeat (sslength ss) (setq e (ssname ss i) i (1+ i))
        (if (= (cdr (assoc 0 (entget e))) "") (setq es (cons e es))))))     ; a table has no type in Lisp
  (oldstuff) (ms-textstyle)
  (setvar "osmode" 0)
  (if (and (null es) (setq e (entsel "\nSelect the table or schedule to update: "))) (setq es (list (car e))))
  ;; nothing may stay selected: -BLOCK would take it too, and the next update repeat it
  (ms-run-script (list "select {\"clear\":true}"))
  (setq n 0)
  (foreach e es (if (= T (ms-up-one e)) (setq n (1+ n))))
  (if es (princ (strcat "\n" (itoa n) " table(s) updated in place.")) (princ "\nNo table selected."))
  (oldback)
  (princ))


;;; --------------------------------------------------------------------------
;;;  Swept paths (stage 1): a rigid vehicle driven forwards at low speed.
;;;  The middle of the front axle follows the path; the rear axle follows it,
;;;  one wheelbase behind (a tractrix). The path is clicked a point at a time
;;;  and never turns tighter than the vehicle's steering lock allows: the front
;;;  axle's tightest turn has radius wheelbase / sin(lock). A click that needs
;;;  more is driven at full lock, then straight; one inside the tightest turn
;;;  circles (drawn as guides) cannot be reached and is refused.
;;;  The vehicle sizes are in the settings (SP<vehicle><size>).
;;; --------------------------------------------------------------------------

;; name, length, width, wheelbase, front overhang, steering lock (degrees).
;; Example sizes, to be checked. The locks of the bus, refuse vehicle and
;; rigid HGV make the outer front corner turn on 12.5 m, the widest circle a
;; vehicle may need; most turn tighter, so these show the most room needed.
;; The articulated HGV is a tractor unit (the first five sizes) with a
;; semi-trailer: the fifth wheel's distance ahead of the tractor's rear axle,
;; the trailer's length, the kingpin's distance behind the trailer's front, and
;; the kingpin to the middle of the trailer's axles. 16.5 m overall.
(setq *ms-sp-vehicles* '(("Car" 5.0 1.9 2.9 0.9 35.0) ("Bus" 12.0 2.55 5.9 2.7 37.0)
                         ("Refuse" 10.0 2.5 4.9 1.7 28.0) ("Rigid" 10.0 2.5 6.0 1.4 34.0)
                         ("Artic" 6.0 2.55 3.8 1.35 20.5 0.6 13.6 1.6 8.1)))
(setq *ms-sp-sizes* '("Length" "Width" "Wheelbase" "FrontOverhang" "Steering"
                      "FifthWheel" "TrailerLength" "TrailerKingpin" "TrailerAxle"))
;; the scaled vehicle has a trailer
(defun ms-sp-artic () (> (length *ms-sp-v*) 6))
;; the kingpin, from the tractor's rear axle r and front axle f
(defun ms-sp-kingpin (f r) (ms-sp-add r (ms-sp-unit (angle r f)) (nth 6 *ms-sp-v*)))
(setq *ms-sp-guides* nil)

(defun ms-sp-vehicle (name / d)
  (setq d (assoc name *ms-sp-vehicles*))
  (cons name (mapcar (function (lambda (k v) (ms-num (strcat "SP" name k) v))) *ms-sp-sizes* (cdr d))))
(defun ms-spo (key def / v) (if (setq v (cdr (assoc key *ms-sp-o*))) v def))

(defun ms-sp-unit (a) (list (cos a) (sin a)))
(defun ms-sp-asin (x) (atan x (sqrt (max 0.0 (- 1.0 (* x x))))))
(defun ms-sp-add (p v k) (list (+ (car p) (* k (car v))) (+ (cadr p) (* k (cadr v)))))
(defun ms-sp-cross (u v) (- (* (car u) (cadr v)) (* (cadr u) (car v))))
(defun ms-sp-dot (u v) (+ (* (car u) (car v)) (* (cadr u) (cadr v))))
(defun ms-sp-sub (p q) (list (- (car p) (car q)) (- (cadr p) (cadr q))))

;; a polyline on the swept path layer; lt nil = continuous. While *ms-sp-col*
;; is set (the vehicle outlines) it has that colour, else the layer's.
(defun ms-sp-pl (pts closed lt / e)
  ;; the line type goes with the layer, and flag 128 (pattern runs on round
  ;; the corners) is set here: CADCraft's entmod would drop the line type
  (setq e (entmake (append (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 *ms-sp-layer*))
                           (if *ms-sp-col* (list (cons 62 *ms-sp-col*)))
                           (if lt (list (cons 6 lt) (cons 48 (ms-scale))) nil)
                           (list '(100 . "AcDbPolyline") (cons 90 (length pts))
                                 (cons 70 (+ (if closed 1 0) (if lt 128 0))))
                           (mapcar (function (lambda (p) (list 10 (car p) (cadr p)))) pts))))
  (if e (entlast)))

;; the vehicle's corners and wheels with the front axle at f, heading a:
;; (front left, front right, rear right, rear left, then the wheels front
;; left, front right, rear right, rear left, then the front axle and rear axle)
;; With a trailer, whose axles' middle is at tp, they go on with the trailer's
;; corners (front left, front right, rear right, rear left) and its wheels
;; (left, right).
(defun ms-sp-points (f a tp / v u n hw ww r ro k ub nb fr rr)
  (setq v *ms-sp-v* u (ms-sp-unit a) n (ms-sp-unit (+ a (/ pi 2))) hw (/ (nth 2 v) 2.0)
        ww (- hw (* 0.1 (ms-scale)))                  ; the outside of the tyres
        r (ms-sp-add f u (- (nth 3 v))) ro (- (nth 1 v) (nth 3 v) (nth 4 v)))
  (append
    (list (ms-sp-add (ms-sp-add f u (nth 4 v)) n hw) (ms-sp-add (ms-sp-add f u (nth 4 v)) n (- hw))
          (ms-sp-add (ms-sp-add r u (- ro)) n (- hw)) (ms-sp-add (ms-sp-add r u (- ro)) n hw)
          (ms-sp-add f n ww) (ms-sp-add f n (- ww)) (ms-sp-add r n (- ww)) (ms-sp-add r n ww))
    (if (and tp (ms-sp-artic))
      (progn
        (setq k (ms-sp-kingpin f r) ub (ms-sp-unit (angle tp k)) nb (ms-sp-unit (+ (angle tp k) (/ pi 2)))
              fr (ms-sp-add k ub (nth 8 v)) rr (ms-sp-add fr ub (- (nth 7 v))))
        (list (ms-sp-add fr nb hw) (ms-sp-add fr nb (- hw)) (ms-sp-add rr nb (- hw)) (ms-sp-add rr nb hw)
              (ms-sp-add tp nb ww) (ms-sp-add tp nb (- ww)))))))

;; the vehicle outline: the body, both axles and a V with its point at the
;; middle of the front
(defun ms-sp-outline (f a tp / q u fo l res)
  (setq q (ms-sp-points f a tp) u (ms-sp-unit a) l (nth 1 *ms-sp-v*)
        *ms-sp-col* (ms-colour "SweptPathVehicleColour" 132))
  (setq res (append
   (if (nth 8 q)                                      ; the trailer and its axles
     (list (ms-sp-pl (list (nth 8 q) (nth 9 q) (nth 10 q) (nth 11 q)) T nil)
           (ms-sp-pl (list (nth 12 q) (nth 13 q)) nil nil)))
   (list (ms-sp-pl (list (nth 0 q) (nth 1 q) (nth 2 q) (nth 3 q)) T nil)
        (ms-sp-pl (list (nth 4 q) (nth 5 q)) nil nil)
        (ms-sp-pl (list (nth 7 q) (nth 6 q)) nil nil)
        (ms-sp-pl (list (ms-sp-add (nth 0 q) u (- (min 1.5 (* 0.15 l))))
                        (ms-sp-add (nth 0 q) (ms-sp-sub (nth 1 q) (nth 0 q)) 0.5)
                        (ms-sp-add (nth 1 q) u (- (min 1.5 (* 0.15 l))))) nil nil)))
        *ms-sp-col* nil)
  res)

;; the guides: the two circles of the front axle's tightest turn, and the
;; direction it is heading
(defun ms-sp-unguide ()
  (foreach e *ms-sp-guides* (if (entget e) (entdel e)))
  (setq *ms-sp-guides* nil))
(defun ms-sp-guide (f h / n)
  (ms-sp-unguide)
  (setq n (ms-sp-unit (+ h (/ pi 2))))
  (foreach s '(1.0 -1.0)
    (entmake (list '(0 . "CIRCLE") (cons 8 *ms-sp-glayer*) (list 10 (car (ms-sp-add f n (* s *ms-sp-rmin*)))
                   (cadr (ms-sp-add f n (* s *ms-sp-rmin*))) 0.0) (cons 40 *ms-sp-rmin*)))
    (setq *ms-sp-guides* (cons (entlast) *ms-sp-guides*)))
  (entmake (list '(0 . "LINE") (cons 8 *ms-sp-glayer*) (list 10 (car f) (cadr f) 0.0)
                 (cons 11 (append (ms-sp-add f (ms-sp-unit h) (* 3.0 (ms-scale))) '(0.0)))))
  (setq *ms-sp-guides* (cons (entlast) *ms-sp-guides*)))

;; the front axle's path from f, heading h, to p, as points about ds apart,
;; and the heading at the end: one arc if it is gentle enough, else full lock
;; to the tangent point, then straight. nil if p cannot be reached.
(defun ms-sp-arcpts (cen a0 sweep r n / i pts)
  (setq i 1)
  (while (<= i n) (setq pts (cons (polar cen (+ a0 (* sweep (/ i (float n)))) r) pts) i (1+ i)))
  (reverse pts))
(defun ms-sp-route (f h p / ds v d c a k n s cen tot dc th tp ln pts)
  (setq ds (* 0.1 (ms-scale)) v (ms-sp-sub p f) d (distance f p)
        c (ms-sp-cross (ms-sp-unit h) v) a (ms-sp-dot (ms-sp-unit h) v))
  (cond
    ((< d (* 0.05 (ms-scale))) nil)
    ((and (> a 0) (<= (abs (setq k (/ (* 2.0 c) (* d d)))) (/ 1.0 *ms-sp-rmin*)))
     ;; one arc (or a straight line) tangent to the heading, through p
     (if (< (abs k) 1e-9)
       (progn (setq n (max 1 (fix (+ 0.5 (/ d ds)))) tot 1)
              (while (<= tot n) (setq pts (cons (ms-sp-add f (ms-sp-unit h) (* d (/ tot (float n)))) pts) tot (1+ tot)))
              (list (reverse pts) h))
       (progn (setq tot (/ (* 2.0 (ms-sp-asin (min 1.0 (/ (* d (abs k)) 2.0)))) (abs k))
                    cen (ms-sp-add f (ms-sp-unit (+ h (/ pi 2))) (/ 1.0 k)))
              (list (ms-sp-arcpts cen (angle cen f) (* k tot) (/ 1.0 (abs k)) (max 1 (fix (+ 0.5 (/ tot ds)))))
                    (+ h (* k tot))))))
    (T
     ;; full lock towards p to the point where the straight to p leaves the
     ;; circle at a tangent. A point a hair inside the circle counts as on it.
     (setq s (if (< c 0) -1.0 1.0)
           cen (ms-sp-add f (ms-sp-unit (+ h (/ pi 2))) (* s *ms-sp-rmin*))
           dc (distance cen p))
     (if (< dc (- *ms-sp-rmin* (* 0.01 (ms-scale))))
       nil
       (progn
         (setq dc (max dc *ms-sp-rmin*)
               th (- (angle cen p) (* s (atan (sqrt (max 0.0 (- (* dc dc) (* *ms-sp-rmin* *ms-sp-rmin*)))) *ms-sp-rmin*)))
               th (* s (- th (angle cen f))))
         (while (< th 0) (setq th (+ th (* 2 pi))))
         (while (>= th (* 2 pi)) (setq th (- th (* 2 pi))))
         (setq pts (if (> (* th *ms-sp-rmin*) (* 0.001 ds))
                     (ms-sp-arcpts cen (angle cen f) (* s th) *ms-sp-rmin* (max 1 (fix (+ 0.5 (/ (* th *ms-sp-rmin*) ds)))))
                     nil)
               tp (if pts (last pts) f) ln (distance tp p))
         (if (> ln (* 0.1 ds))                     ; under 1 cm left: the arc is enough
           (progn (setq n (max 1 (fix (+ 0.5 (/ ln ds)))) tot 1)
                  (while (<= tot n) (setq pts (append pts (list (ms-sp-add tp (ms-sp-unit (angle tp p)) (* ln (/ tot (float n)))))) tot (1+ tot)))))
         (list pts (+ h (* s th))))))))

;; the rear axle, one wheelbase behind, pulled after the front axle moving
;; from f to p, in five small steps for accuracy; and a trailer's axles tp,
;; pulled after the kingpin the same way. Returns (rear axle, trailer axles).
(defun ms-sp-follow (f p r wb tp / i q)
  (setq i 1)
  (while (<= i 5)
    (setq q (ms-sp-add f (ms-sp-sub p f) (/ i 5.0)) r (ms-sp-add q (ms-sp-unit (angle q r)) wb) i (1+ i))
    (if tp (setq tp (ms-sp-add (ms-sp-kingpin q r) (ms-sp-unit (angle (ms-sp-kingpin q r) tp)) (nth 9 *ms-sp-v*)))))
  (list r tp))

;; drive the front axle along pts from the state (f r): the rear axle follows,
;; one wheelbase behind. Draws the tracks, and outlines every so far and at
;; the end. Returns (new state, entities, front distance, most steering used).
;; With a trailer the state also holds its axles, and the most articulation
;; (the angle between tractor and trailer) is returned too.
(defun ms-sp-drive (st route / pts f r wb tr q a ents run mx dl h0 tp art rt)
  (setq pts (car route) f (car st) r (cadr st) run (caddr st) tp (nth 4 st) wb (nth 3 *ms-sp-v*) mx 0.0 art 0.0
        tr (list (ms-sp-points f (angle r f) tp)) h0 (angle f (car pts)))
  (foreach p (vl-remove-if (function (lambda (x) (< (distance f x) (* 0.001 (ms-scale))))) pts)
    (setq h0 (angle f p) dl (distance f p)
          rt (ms-sp-follow f p r wb tp) r (car rt) tp (cadr rt) f p a (angle r f)
          mx (max mx (abs (ms-sp-angdiff h0 a))) run (+ run dl)
          tr (cons (ms-sp-points f a tp) tr))
    (if tp (setq art (max art (abs (ms-sp-angdiff a (angle tp (ms-sp-kingpin f r)))))))
    (if (>= run *ms-sp-next*)
      (setq ents (append (ms-sp-outline f a tp) ents) *ms-sp-next* (+ *ms-sp-next* *ms-sp-every*))))
  (setq tr (reverse tr))
  ;; the tracks: wheels continuous, body corners broken. Under a trailer the
  ;; tractor's rear corners are left out: the trailer's own corners are drawn.
  (foreach i (if tp '(4 5 6 7 12 13) '(4 5 6 7))
    (setq ents (cons (ms-sp-pl (mapcar (function (lambda (x) (nth i x))) tr) nil nil) ents)))
  (if *ms-sp-body*
    (foreach i (if tp '(0 1 8 9 10 11) '(0 1 2 3))
      (setq ents (cons (ms-sp-pl (mapcar (function (lambda (x) (nth i x))) tr) nil "300-150") ents))))
  (if (not *ms-sp-ends*) (setq ents (append (ms-sp-outline f a tp) ents)))
  (list (list f r run (cadr route) tp) (vl-remove nil ents) mx art))
(defun ms-sp-angdiff (a b / d)
  (setq d (- a b))
  (while (> d pi) (setq d (- d (* 2 pi))))
  (while (< d (- pi)) (setq d (+ d (* 2 pi))))
  d)

;; Esc while the points are being picked finishes the swept path as Enter
;; does (the end outline, the block, the note); then the usual tidy up
(defun ms-sp-trap (msg)
  (setq *ms-sp-col* nil)
  (ms-sp-unguide)
  (if (and *ms-sp-run* (wcmatch (strcase msg) "*CANCEL*,*QUIT*,*EXIT*,*BREAK*"))
    (ms-sp-finish))
  (setq *ms-sp-run* nil)
  (trap1 msg))

;; finish: with Start and end only, the outline where the vehicle stops; then
;; everything into one block if asked, and the summary.
;; *ms-sp-run* is (vn p0 all hist st mx art).
(defun ms-sp-finish (/ vn p0 all hist st mx art)
  (setq vn (nth 0 *ms-sp-run*) p0 (nth 1 *ms-sp-run*) all (nth 2 *ms-sp-run*) hist (nth 3 *ms-sp-run*)
        st (nth 4 *ms-sp-run*) mx (nth 5 *ms-sp-run*) art (nth 6 *ms-sp-run*) *ms-sp-run* nil)
  (ms-sp-unguide)
  (if (and *ms-sp-ends* hist)
    (setq all (append (ms-sp-outline (car st) (angle (cadr st) (car st)) (nth 4 st)) all)))
  (foreach x hist (setq all (append (cadr x) all)))
  (setq all (vl-remove-if-not (function (lambda (e) (and e (entget e)))) all))
  (if (and all (= (ms-spo "block" (ms-getd "SweptPathBlock" "No")) "Yes"))
    (ms-combine all p0 0.0))
  (princ (strcat "\nSwept path: " vn ", " (ms-cr-m (caddr st)) " driven, steering up to "
                 (rtos (ms-deg mx) 2 0) " of " (rtos (nth 5 (ms-sp-vehicle vn)) 2 0)
                 " degrees"
                 (if (ms-sp-artic) (strcat ", trailer at up to " (rtos (ms-deg art) 2 0) " degrees to the tractor") "")
                 ". A basic low speed check: not a substitute for full swept path software."))
  (if (> art (/ pi 2))
    (princ "\nThe trailer folded past 90 degrees to the tractor: a real one would jack-knife. Take the turn wider.")))

;; turning radii of the scaled vehicle v: (kerb-to-kerb wall-to-wall).
;; Kerb to kerb is the path of the outer front wheel, taken at the full body
;; width; wall to wall the path of the outer front corner of the body.
;; With a trailer, a third: the inside of the trailer's wheels once it has
;; settled on the tightest turn, or nil if it never settles (it would go on
;; folding in towards a jack-knife).
(defun ms-sp-radii (v / rr x k)
  (setq rr (/ (nth 3 v) (/ (sin (nth 5 v)) (cos (nth 5 v))))     ; rear axle middle
        x (+ rr (/ (nth 2 v) 2.0)))
  (append
    (list (sqrt (+ (* x x) (* (nth 3 v) (nth 3 v))))
          (sqrt (+ (* x x) (expt (+ (nth 3 v) (nth 4 v)) 2))))
    (if (> (length v) 6)
      (progn (setq k (- (+ (* rr rr) (* (nth 6 v) (nth 6 v))) (* (nth 9 v) (nth 9 v))))
             (list (if (> k 0) (- (sqrt k) (/ (nth 2 v) 2.0))))))))

;; the note behind the vehicle at the start: its name and turning radii.
;; f is the middle of the front axle, a the heading. Returns the text entities.
(defun ms-sp-note (vn f a / v th rad q dx dy l1 l2 j1 j2 hz vt mk)
  (setq v *ms-sp-v* th (* (/ (ms-num "SweptPathTextHeight" 500.0) 1000.0) (ms-scale))
        rad (ms-sp-radii v)
        ;; 1 m behind the rear of the body, or of the trailer
        q (ms-sp-add f (ms-sp-unit a)
                     (- (+ (if (ms-sp-artic)
                             (+ (- (nth 3 v) (nth 6 v)) (- (nth 7 v) (nth 8 v)))
                             (- (nth 1 v) (nth 4 v)))
                           (ms-scale))))
        dx (- (cos a)) dy (- (sin a))
        l1 (strcat (if (= vn "Artic") "Articulated HGV" vn) " swept path")
        l2 (strcat "Minimum turning radius " (ms-cr-m (car rad)) " kerb to kerb, "
                   (ms-cr-m (cadr rad)) " wall to wall"
                   (if (caddr rad) (strcat ", trailer inside " (ms-cr-m (caddr rad))) "")))
  ;; the text runs away from the vehicle, whichever way it faces
  (if (>= (abs dx) (abs dy))
    (setq hz (if (< dx 0) 2 0) vt 2
          j1 (list (car q) (+ (cadr q) (* 0.8 th))) j2 (list (car q) (- (cadr q) (* 0.8 th))))
    (if (< dy 0)
      (setq hz 1 vt 3 j1 q j2 (list (car q) (- (cadr q) (* 1.6 th))))
      (setq hz 1 vt 1 j2 q j1 (list (car q) (+ (cadr q) (* 1.6 th))))))
  (defun mk (txt p)
    (entmake (list '(0 . "TEXT") (cons 8 *ms-sp-layer*) (list 10 (car p) (cadr p) 0.0)
                   (cons 40 th) (cons 1 txt) (cons 7 (getvar "textstyle")) (cons 50 0.0)
                   (cons 72 hz) (list 11 (car p) (cadr p) 0.0) (cons 73 vt)))
    (entlast))
  (list (mk l1 j1) (mk l2 j2)))

(defun c:MSSweptPath (/ vn p0 p1 h st hist all pt res pts mx art used done ok ent v0 tp0 k)
  (oldstuff)
  (setq *error* ms-sp-trap *ms-sp-run* nil)
  (ms-sp-unguide)
  (setq *ms-sp-o* *MS-SP-OPTS* *MS-SP-OPTS* nil)
  (setq vn (cdr (assoc "vehicle" *ms-sp-o*)))
  (if (null vn)
    (progn (initget "Car Bus Refuse Rigid Artic")
           (setq vn (getkword "\nVehicle [Car/Bus/Refuse/Rigid/Artic] <Bus>: "))))
  (if (not (assoc vn *ms-sp-vehicles*)) (setq vn "Bus"))
  (if (null *ms-sp-o*)                       ; typed, not from the ribbon's picture window
    (progn (initget "Along Ends")
           (setq k (getkword "\nVehicle outlines along the path, or at the start and end only [Along/Ends] <Along>: "))
           (if (= k "Ends") (setq *ms-sp-o* (list (cons "ends" "Yes"))))))
  (setq *ms-sp-v* (ms-sp-vehicle vn)
        *ms-sp-every* (* (ms-scale) (ms-spo "every" (ms-num "SweptPathOutlines" 10.0)))
        *ms-sp-body* (/= (ms-spo "body" "Yes") "No")
        *ms-sp-ends* (= (ms-spo "ends" "No") "Yes")
        *ms-sp-layer* (ms-getd "SweptPathLayer" "MS_SweptPath")
        *ms-sp-glayer* (strcat *ms-sp-layer* "_Guides"))
  (if (or *ms-sp-ends* (<= *ms-sp-every* 0)) (setq *ms-sp-every* 1e99))
  (cond
    ((or (<= (nth 3 *ms-sp-v*) 0) (<= (nth 5 *ms-sp-v*) 0) (>= (nth 5 *ms-sp-v*) 80)
         (< (- (nth 1 *ms-sp-v*) (nth 3 *ms-sp-v*) (nth 4 *ms-sp-v*)) 0)
         (and (nth 6 *ms-sp-v*)                ; a trailer: its axles behind the kingpin, inside it
              (or (<= (nth 9 *ms-sp-v*) 0) (< (nth 8 *ms-sp-v*) 0)
                  (> (+ (nth 8 *ms-sp-v*) (nth 9 *ms-sp-v*)) (nth 7 *ms-sp-v*)))))
     (princ (strcat "\nThe " vn " sizes in Settings are not possible: check the wheelbase, overhang and steering lock.")))
    (T
     ;; sizes in metres, times the drawing scale
     (setq v0 *ms-sp-v*
           *ms-sp-v* (append (list vn) (mapcar (function (lambda (x) (* x (ms-scale)))) (list (nth 1 v0) (nth 2 v0) (nth 3 v0) (nth 4 v0)))
                             (list (degrad (nth 5 v0)))
                             (mapcar (function (lambda (x) (* x (ms-scale)))) (cdr (cdr (cdr (cdr (cdr (cdr v0))))))))
           *ms-sp-rmin* (/ (nth 3 *ms-sp-v*) (sin (nth 5 *ms-sp-v*))))
     (ms-layer *ms-sp-glayer* 8)
     (ms-layer *ms-sp-layer* (ms-colour "SweptPathColour" 6))
     (ms-load-ltype "300-150")
     (setq p0 (getpoint (strcat "\n" vn ": middle of the front axle at the start: ")))
     (if p0 (setq p1 (getpoint p0 "\nDirection the vehicle faces: ")))
     (if (and p1 (> (distance (ms-2d p0) (ms-2d p1)) 1e-6))
       (progn
         (setq p0 (ms-2d p0) h (angle p0 (ms-2d p1))
               tp0 (if (ms-sp-artic)              ; the trailer's axles, straight behind
                     (ms-sp-add p0 (ms-sp-unit h) (- (+ (- (nth 3 *ms-sp-v*) (nth 6 *ms-sp-v*)) (nth 9 *ms-sp-v*)))))
               st (list p0 (ms-sp-add p0 (ms-sp-unit h) (- (nth 3 *ms-sp-v*))) 0.0 h tp0)
               *ms-sp-next* *ms-sp-every*
               all (ms-sp-outline p0 h tp0) mx 0.0 art 0.0)
         (ms-textstyle)
         (setq all (append (ms-sp-note vn p0 h) all))
         (princ (strcat "\n" vn ": minimum turning radius " (ms-cr-m (car (ms-sp-radii *ms-sp-v*))) " kerb to kerb, "
                        (ms-cr-m (cadr (ms-sp-radii *ms-sp-v*))) " wall to wall."))
         (princ (strcat "\n" vn ": tightest turn of the front axle " (ms-cr-m *ms-sp-rmin*) " radius ("
                        (rtos (nth 5 (ms-sp-vehicle vn)) 2 0) " degree lock). The circles show where it cannot reach."))
         (while (not done)
           (setq *ms-sp-run* (list vn p0 all hist st mx art))
           (ms-sp-guide (car st) (cadddr st))
           (initget "Undo Straight")
           (setq pt (getpoint (car st) "\nNext point for the front axle [Undo/Straight] <finish>: "))
           (cond
             ((null pt) (setq done T))
             ((= pt "Undo")
              (if hist
                (progn (foreach e (cadar hist) (if (entget e) (entdel e)))
                       (setq st (car (car hist)) *ms-sp-next* (caddr (car hist)) hist (cdr hist)))
                (princ "\nNothing to undo.")))
             (T
              (if (= pt "Straight")
                (progn (initget 6)
                       (setq pt (getdist "\nDistance straight ahead: "))
                       (if pt (setq pt (ms-sp-add (car st) (ms-sp-unit (cadddr st)) pt)))))
              (cond
                ((null pt))
                ((null (setq pts (ms-sp-route (car st) (cadddr st) (ms-2d pt))))
                 (princ (strcat "\nThe " vn " cannot reach that point going forwards: it is inside its tightest turn, or too close.")))
                (T
                 (setq ok *ms-sp-next* res (ms-sp-drive st pts))
                 (setq hist (cons (list st (cadr res) ok) hist)
                       st (car res) mx (max mx (caddr res)) art (max art (cadddr res))))))))
         (setq *ms-sp-run* (list vn p0 all hist st mx art))
         (ms-sp-finish)))))
  (oldback))

(princ (strcat "\nMini Signals " *MS-VERSION* " loaded."))
(princ)
