package com.nubia.rmcontrol;
public class CoolingTile extends LevelTile {
    static final String PROP_LEVEL = "persist.sys.cooling.level";

    protected String propKey() { return PROP_LEVEL; }
    protected int maxLevel() { return 1; }               // Off / On — piezo micropump is on/off (stock liquid_cooling_off_on)
    protected int iconRes() { return R.drawable.ic_cooling; }
    protected String baseLabel() { return getString(R.string.tile_cooling); }
    protected String levelName(int l) { return l == 0 ? getString(R.string.off) : getString(R.string.on); }
}
