// Controller voices of the path practices (same names as backend atc_radio.CONTROLLERS).
// Each practice keeps one voice from start to finish; the next practice gets the next voice.
const CONTROLLERS = ['brian', 'roger', 'sarah'];
let turn = Math.floor(Math.random() * CONTROLLERS.length);

export const nextControllerVoice = (): string => {
  turn = (turn + 1) % CONTROLLERS.length;
  return CONTROLLERS[turn];
};
