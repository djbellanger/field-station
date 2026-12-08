package com.djbellanger.fieldstation;

/** 1x1 tile: problem. */
public class TileProblem extends TileWidget {
    @Override String glyph() { return "!"; }
    @Override String label() { return "PROBLEM"; }
    @Override String action() { return "problem"; }
    @Override int code() { return 31; }
}
