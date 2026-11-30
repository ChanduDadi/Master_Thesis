#################################################################################
## Makefile for LaTeX documents (THWS template; changed: chapters/ and figures
## are dependencies, so editing a chapter triggers a rebuild)
##
## usage:
##    make        - build thesis-anonymous.pdf and thesis-withauthorname.pdf
##    make clean  - remove build files
#################################################################################
.PHONY: all clean makepdf

FILE        = thesis
BIBTEXDB    = literatur.bib
TEXSRC      = $(FILE).tex
DEPS        = $(TEXSRC) $(BIBTEXDB) $(wildcard chapters/*.tex) $(wildcard figures/*)
FILEPDF     = $(FILE).pdf
FILEAPDF    = $(FILE)-anonymous.pdf
FILEBPDF    = $(FILE)-withauthorname.pdf

PDFLATEX    = pdflatex -interaction=nonstopmode -halt-on-error
PDFAOPT     = "\input{$(TEXSRC)}"
PDFBOPT     = "\def\iswithfullname{1} \input{$(TEXSRC)}"
BIBTEX      = biber
BIBOPT      = --min-crossrefs=99

all: makepdf

makepdf: $(FILEAPDF) $(FILEBPDF)

$(FILEBPDF): $(DEPS)
	$(PDFLATEX) $(PDFBOPT) && $(BIBTEX) $(FILE) && $(PDFLATEX) $(PDFBOPT) && $(PDFLATEX) $(PDFBOPT)
	mv $(FILEPDF) $(FILEBPDF)

$(FILEAPDF): $(DEPS)
	$(PDFLATEX) $(PDFAOPT) && $(BIBTEX) $(FILE) && $(PDFLATEX) $(PDFAOPT) && $(PDFLATEX) $(PDFAOPT)
	mv $(FILEPDF) $(FILEAPDF)

clean:
	$(RM) *.aux chapters/*.aux *.dvi *.ps *.bbl *.log *.toc *~
	$(RM) *.blg *.lot *.out *.brf *.lof *.tps
	$(RM) *.run.xml *.lol *.bcf *-blx.bib
	$(RM) $(FILEPDF) $(FILEAPDF) $(FILEBPDF)
