.PHONY: all

all: build/artigo.pdf

build/artigo.pdf: src/artigo.tex src/IEEEtran.cls src/resultados.png
	mkdir -p build/out
	TEXINPUTS="$(CURDIR)/src:" latexmk -pdf -interaction=nonstopmode -halt-on-error -file-line-error -outdir=build/out src/artigo.tex
	cp build/out/artigo.pdf $@

src/resultados.png: src/gerar_graficos.py ../04_resultado/reports/t1-robustez-20261204T1657Z/resumo.csv ../04_resultado/reports/t5-bacterias-20261204T1717Z/resumo.csv
	python3 src/gerar_graficos.py
