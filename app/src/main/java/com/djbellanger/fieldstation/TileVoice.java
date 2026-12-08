package com.djbellanger.fieldstation;

/** 1x1 tile: talk. */
public class TileVoice extends TileWidget {
    @Override String glyph() { return "◎"; }
    @Override String label() { return "TALK"; }
    @Override String action() { return "voice"; }
    @Override int code() { return 33; }
}
