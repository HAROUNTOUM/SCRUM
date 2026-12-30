# Compilation des rapports de sprint et de la revue finale (XeLaTeX)
XELATEX ?= xelatex
BUILDDIR := build
REPORTS := sprint1-cadrage sprint2-socle sprint3-integration revue-finale

.PHONY: all clean $(REPORTS)

all: $(REPORTS)

$(REPORTS):
	@mkdir -p $(BUILDDIR)
	$(XELATEX) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILDDIR) $@.tex >/dev/null
	$(XELATEX) -interaction=nonstopmode -halt-on-error -output-directory=$(BUILDDIR) $@.tex >/dev/null
	cp $(BUILDDIR)/$@.pdf $@.pdf
	@echo "OK -> $@.pdf ($$(pdfinfo $@.pdf | awk '/^Pages:/ {print $$2}') pages)"

clean:
	rm -rf $(BUILDDIR) *.pdf
