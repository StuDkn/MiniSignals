;;; Traffic Model for CADCraft: the part that runs inside CADCraft.
;;; The Traffic Model window loads this file; see README.md.

(regapp "MSMODEL")

(defun mod-r (v) (rtos v 2 8))
(defun mod-xy (p) (strcat (mod-r (car p)) "," (mod-r (cadr p))))

;; every object of the model, one line each: handle|item|points|data (points and data on key objects only)
(defun mod-dump (/ ss i d x tag data pts out)
  (setq out "" i 0)
  (if (setq ss (ssget "X" '((8 . "MS_Model_*"))))
    (while (< i (sslength ss))
      (setq d (entget (ssname ss i) '("MSMODEL"))
            x (cdr (assoc -3 d))
            x (if x (cdr (car x)))
            tag (if x (cdr (car x)) "")
            data "" pts "")
      (foreach s (cdr x) (setq data (strcat data (cdr s))))
      (if (/= data "")
        (foreach c d (if (= (car c) 10) (setq pts (strcat pts (mod-xy (cdr c)) ";")))))
      (if (/= tag "")
        (setq out (strcat out (cdr (assoc 5 d)) "|" tag "|" pts "|" data "\n")))
      (setq i (1+ i))))
  out)

(defun mod-del (hs / e)
  (foreach h hs (if (and (setq e (handent h)) (entget e)) (entdel e))))

(defun mod-last () (entlast))

;; group everything drawn after e0, so CADCraft's own Move and Rotate take the whole item
(defun mod-group (name e0 / e ss)
  (setq ss (ssadd) e (if e0 (entnext e0) (entnext)))
  (while e (ssadd e ss) (setq e (entnext e)))
  (if (> (sslength ss) 1)
    (command "-group" "_create" "*" name ss "")))

(defun mod-write (rows / f)
  (setq f (open *MOD-OUT* "w"))
  (foreach r rows (write-line r f))
  (close f))

(defun mod-line (a b)
  (entmake (list '(0 . "LINE") '(8 . "MS_Model_Pick") '(62 . 30)
                 (list 10 (car a) (cadr a) 0.0) (list 11 (car b) (cadr b) 0.0)))
  (entlast))

;; *MOD-MODE*: "points" until Enter, "two" points or "one" point.
;; *MOD-SAY*: the prompts for the first point, the second, and the ones after it.
(defun c:MODPICK (/ p q pts tmp e say)
  (setq say *MOD-SAY*)
  (if (setq p (getpoint (strcat "\n" (car say) ": ")))
    (if (= *MOD-MODE* "one")
      (mod-write (list (mod-xy p)))
      (progn
        (setq pts (list p))
        (while (and p (setq q (getpoint p (strcat "\n" (if (and (cddr say) (cdr pts)) (caddr say) (cadr say)) ": "))))
          (setq pts (cons q pts))
          (if (= *MOD-MODE* "two")
            (setq p nil)
            (setq tmp (cons (mod-line p q) tmp) p q)))
        (foreach e tmp (entdel e))
        (mod-write (mapcar 'mod-xy (reverse pts))))))
  (princ))
(princ)
