"""Deduplicate texture and buffer bindings, preserving all surface marks."""
from pathlib import Path
from pagani_mirror import patch


def apply(file):
    src=Path(__file__).with_suffix(".h").read_text().replace("#pragma once","")
    container=file.parent/"annibalemetal.m"
    a='#include "annibalemetal_commandbuffer.inc"'
    patch(container,[(a,src+"\n"+a)])
    a='    unsigned pkx_nt=0, pkx_nb=0;'
    patch(file,[
        (a,a+'\n    struct pkx_index_set pkx_it={0},pkx_ib={0};'),
        ('       if (pkx_nb==256) pkx_select=false; \\\n       else pkx_b[pkx_nb++]=[obj_b mesaBuffer];',
         '       if (!pkx_unique_buffer(&pkx_ib,pkx_b,&pkx_nb,[obj_b mesaBuffer])) pkx_select=false;'),
        ('        if (pkx_nt==256) pkx_select=false; \\\n        if (pkx_select) pkx_t[pkx_nt++]=[o mesaTexture];',
         '        if (pkx_select && !pkx_unique_texture(&pkx_it,pkx_t,&pkx_nt,[o mesaTexture])) pkx_select=false;')])
