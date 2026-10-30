/* Browser-local study edits, not a record of played poker actions. */
(function (root, factory) {
  const api = factory();
  if (typeof module !== 'undefined' && module.exports) module.exports = api;
  else root.PokerHistory = api;
})(globalThis, function () {
  const copy = value => JSON.parse(JSON.stringify(value));
  const equal = (a, b) => JSON.stringify(a) === JSON.stringify(b);

  class Journal {
    constructor(saved = null, valid = () => true, limit = 40) {
      this.entries = []; this.cursor = -1; this.limit = limit; this.mergeKey = null;
      try {
        if (saved?.version !== 1 || !Array.isArray(saved.entries) || !saved.entries.length ||
            saved.entries.length > limit || !Number.isInteger(saved.cursor) ||
            saved.cursor < 0 || saved.cursor >= saved.entries.length ||
            !saved.entries.every(entry => typeof entry.label === 'string' && entry.label.length <= 100 && valid(entry.spot))) return;
        this.entries = copy(saved.entries); this.cursor = saved.cursor;
      } catch { /* Damaged storage must not prevent using the study app. */ }
    }
    current() { return this.cursor < 0 ? null : copy(this.entries[this.cursor].spot); }
    matches(spot) { return this.cursor >= 0 && equal(this.entries[this.cursor].spot, spot); }
    record(spot, label, mergeKey = null) {
      if (this.matches(spot)) { if (mergeKey !== this.mergeKey) this.mergeKey = null; return false; }
      const entry = {spot: copy(spot), label};
      if (mergeKey && mergeKey === this.mergeKey && this.cursor === this.entries.length - 1 && this.cursor > 0) {
        if (equal(this.entries[this.cursor - 1].spot, spot)) {
          this.entries.pop(); this.cursor--; this.mergeKey = null; return true;
        }
        this.entries[this.cursor] = entry;
      } else {
        this.entries = this.entries.slice(0, this.cursor + 1); this.entries.push(entry);
        if (this.entries.length > this.limit) this.entries.shift();
        this.cursor = this.entries.length - 1;
      }
      this.mergeKey = mergeKey; return true;
    }
    canUndo(spot) { return this.cursor >= 0 && (!this.matches(spot) || this.cursor > 0); }
    canRedo(spot) { return this.matches(spot) && this.cursor < this.entries.length - 1; }
    undo(spot) { return this.canUndo(spot) ? this.move(this.matches(spot) ? this.cursor - 1 : this.cursor) : null; }
    redo(spot) { return this.canRedo(spot) ? this.move(this.cursor + 1) : null; }
    move(index) {
      if (!Number.isInteger(index) || index < 0 || index >= this.entries.length) return null;
      this.cursor = index; this.mergeKey = null; return this.current();
    }
    serialize() { return copy({version: 1, entries: this.entries, cursor: this.cursor}); }
  }
  return {Journal};
});
