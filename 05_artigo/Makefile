.PHONY: all

all: build/artigo.pdf

build/artigo.pdf: src/artigo.tex src/IEEEtran.cls
	mkdir -p build/out
	TEXINPUTS="$(CURDIR)/src:" latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error -outdir=build/out src/artigo.tex
	cp build/out/artigo.pdf $@
