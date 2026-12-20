// Removes UIBackgroundModes from Info.plist when no background mode is left.
// The app has no background audio (App Store guideline 2.5.4); expo-video leaves an empty array.
const { withInfoPlist } = require('expo/config-plugins');

module.exports = function withoutEmptyBackgroundModes(config) {
  return withInfoPlist(config, (cfg) => {
    const modes = cfg.modResults.UIBackgroundModes;
    if (Array.isArray(modes)) {
      const left = modes.filter((m) => m !== 'audio');
      if (left.length) cfg.modResults.UIBackgroundModes = left;
      else delete cfg.modResults.UIBackgroundModes;
    }
    return cfg;
  });
};
