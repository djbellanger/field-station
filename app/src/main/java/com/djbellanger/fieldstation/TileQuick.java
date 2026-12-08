package com.djbellanger.fieldstation;

/** 1x1 tile: quick. */
public class TileQuick extends TileWidget {
    @Override String glyph() { return "+"; }
    @Override String label() { return "QUICK"; }
    @Override String action() { return "quick"; }
    @Override int code() { return 32; }
}
