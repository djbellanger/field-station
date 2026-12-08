package com.djbellanger.fieldstation;

/** 1x1 tile: photo. */
public class TilePhoto extends TileWidget {
    @Override String glyph() { return "▣"; }
    @Override String label() { return "PHOTO"; }
    @Override String action() { return "photo"; }
    @Override int code() { return 34; }
}
