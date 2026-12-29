;;; Controller Forms: what a drawing holds, as lines of text for ControllerForms.py.
;;; It only reads: nothing on the drawing is changed. MiniSignals.lsp must be loaded.
;;; Fields are split by | and a list of points is x,y;x,y

(defun cf-n (x) (rtos x 2 4))
(defun cf-p (p) (strcat (cf-n (car p)) "|" (cf-n (cadr p))))
(defun cf-s (s / out i c)                    ; text without the characters that split the lines
  (setq out "" i 1 s (if s s ""))
  (while (<= i (strlen s))
    (setq c (substr s i 1) i (1+ i))
    (setq out (strcat out (if (member c '("|" "\n" "\r")) " " c))))
  out)
(defun cf-pts (l / s)
  (foreach p l (setq s (strcat (if s (strcat s ";") "") (cf-n (car p)) "," (cf-n (cadr p)))))
  (if s s ""))
(defun cf-add (l / s)
  (foreach x l (setq s (if s (strcat s "|" x) x)))
  (setq *cf* (cons s *cf*)))

;; entities of model space that match the filter, as entget lists
(defun cf-each (flt / ss i out)
  (if (setq ss (ms-ss-model (ssget "_X" flt)))
    (progn (setq i 0)
      (repeat (sslength ss) (setq out (cons (entget (ssname ss i)) out) i (1+ i)))))
  out)

(defun cf-dump (/ inv r k heads)
  (setq *cf* nil *ms-ph-alloc* nil *ms-lp-got* nil)
  (cf-add (list "scale" (cf-n (ms-scale))))
  (setq r (ms-ph-rows) heads (car r) inv (ms-inv-all))
  ;; every block with a place on the drawing
  (foreach b inv (cf-add (list "block" (cf-s (car b)) (cf-p (cadr b)))))
  ;; heads and their letters: letter, base, state, kind, arrow, place, pole, whether the letter is the arrow's
  (foreach a *ms-ph-alloc*
    (setq k (car (cadr a)))
    (cf-add (list "head" (cf-s (car a)) (car k) (cf-s (cadr k)) (caddr k) (if (cadddr k) (cadddr k) "")
                  (cf-p (cadr (cadr a))) (cf-s (cadddr (cadr a))) (if (caddr a) "1" ""))))
  (foreach l (ms-inv-tags inv "Phase_Letter") (cf-add (list "letter" (cf-s (car l)) (cf-p (cadr l)))))
  (foreach x (ms-ig-results) (cf-add (cons "ig" (mapcar 'cf-s x))))
  ;; loops: name, distance, kind, outline
  (ms-lp-rows nil "" "")
  (foreach g *ms-lp-got*
    (foreach w (cdr g)
      (cf-add (list "loop" (cf-s (car (caddr (car g)))) (cf-s (cadr (caddr (car g)))) (car w) (cf-pts (caddr w))))))
  ;; the stages drawn with the Staging tab: boxes, symbols and letters
  (foreach d (cf-each '((0 . "INSERT") (2 . "Stage_Block,GA*,STP*")))
    (cf-add (list "stage" (cdr (assoc 2 d)) (cf-p (cdr (assoc 10 d))) (cf-n (cdr (assoc 41 d)))
                  (cf-s (cdr (assoc 5 d))))))
  (foreach d (cf-each (list '(0 . "TEXT,MTEXT") (cons 8 (ReturnStagingLayer))))
    (cf-add (list "stagetext" (cf-s (ms-lp-plain (cdr (assoc 1 d)))) (cf-p (cdr (assoc 10 d))))))
  ;; road names
  (foreach d (cf-each '((0 . "TEXT,MTEXT")))
    (if (wcmatch (strcase (cdr (assoc 1 d))) "*ROAD*,*STREET*,*LANE*,*HILL*,*PLACE*,*AVENUE*,*WAY*,*DRIVE*,*CLOSE*,*RD*,*ST,*AVE*,*GROVE*,*PARADE*,*CRESCENT*,*GARDENS*,*BRIDGE*,*A#*,*B###*")
      (cf-add (list "text" (cf-s (ms-lp-plain (cdr (assoc 1 d)))) (cf-p (cdr (assoc 10 d))) (cf-n (cdr (assoc 40 d)))))))
  (if (and heads (null *ms-ph-alloc*)) "OLD"           ; an earlier Mini Signals is loaded: these are not kept
    (progn (setq r nil)
      (foreach l *cf* (setq r (cons l r)))
      (ms-tab-join r "\n"))))

;; the names of the blocks that have entries to read: drawing frames, and stage boxes
(defun cf-frames (/ ss i n out)
  (if (setq ss (ssget "_X" '((0 . "INSERT") (2 . "MS Frame*,Stage_Block"))))
    (progn (setq i 0)
      (repeat (sslength ss)
        (setq n (cdr (assoc 2 (entget (ssname ss i)))) i (1+ i))
        (if (not (member n out)) (setq out (cons n out))))))
  (if out (ms-tab-join out "|") ""))
;; a box picked for the site layout, *CF-SHAPE* times as wide as it is high. A box drawn for the moment is dragged out from its
;; top left corner by SCALE, which keeps its shape; its corners go to the file *CF-OUT* and it is taken away again.
(defun c:CFAREA (/ p w e h f d g k)
  (sssetfirst nil nil)                                   ; so that SCALE has only the box
  (setq h (/ 1.0 (sqrt (+ 1.0 (* *CF-SHAPE* *CF-SHAPE*)))) g (* h *CF-SHAPE*) k "Undo")   ; one unit from corner to corner
  (while (and (= k "Undo") (setq p (getpoint "\nClick the top left corner of the area for the site layout: ")))
    (setq w (trans p 1 0))
    (entmake (list '(0 . "LWPOLYLINE") '(100 . "AcDbEntity") (cons 8 (cf-seen-layer)) '(62 . 30) '(100 . "AcDbPolyline") '(90 . 4) '(70 . 1)
                   (cons 10 (list (car w) (cadr w))) (cons 10 (list (+ (car w) g) (cadr w)))
                   (cons 10 (list (+ (car w) g) (- (cadr w) h))) (cons 10 (list (car w) (- (cadr w) h)))))
    (setq *CF-E* (entlast) e *CF-E*)
    (princ "\nMove down and right until the box covers the area, then click. Type U to undo.")
    (command "_.SCALE" e "" p pause)
    (setq d (entget e))
    (if (< (abs (- (car (cdr (assoc 10 (cdr (member (assoc 10 d) d))))) (car w) g)) (* 1e-6 g))   ; the box is as it was: SCALE turned
      (progn (command) (setq k "Undo"))                  ; down what was typed, such as U, and is still waiting, so it is stopped
      (progn
        (initget "Undo")
        (setq k (getpoint "\nPress Enter or click to use this box, or [Undo]: "))))
    (if (/= k "Undo")
      (progn
        (setq f (open *CF-OUT* "w"))
        (foreach x d (if (= (car x) 10) (write-line (strcat (rtos (cadr x) 2 6) "," (rtos (caddr x) 2 6)) f)))
        (close f)))
    (cf-area-off))
  (cf-area-end)
  (princ))
(defun cf-area-off (/ n)                                 ; takes away the box, if there is one
  (while *CF-E*
    (setq n (entnext *CF-E*))
    (if (entget *CF-E*) (entdel *CF-E*))
    (setq *CF-E* n))
  "")
;; Enter repeats the last command, which would be SCALE: this makes it one that does no harm
(defun cf-area-end () (command "_.REDRAW") "")
(defun cf-seen-layer (/ d)                               ; the current layer, or 0 if that is off or locked
  (setq d (tblsearch "LAYER" (getvar "clayer")))
  (if (or (null d) (< (cdr (assoc 62 d)) 0) (= 4 (logand 4 (cdr (assoc 70 d))))) "0" (getvar "clayer")))
(princ)
