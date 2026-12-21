import { createAvatar } from '@dicebear/core';
import * as initials from '@dicebear/initials';
import * as lorelei from '@dicebear/lorelei';
import * as adventurer from '@dicebear/adventurer';
import * as shapes from '@dicebear/shapes';
import * as thumbs from '@dicebear/thumbs';
import * as funEmoji from '@dicebear/fun-emoji';

const styles = { initials, lorelei, adventurer, shapes, thumbs, funEmoji };

export function render(style, options = {}) {
  const source = styles[style];
  if (!source) return '';
  const opts = { seed: String(options.seed || 'Selkimi').slice(0, 80), size: 96 };
  const color = String(options.background || '');
  if (/^[0-9a-fA-F]{6}$/.test(color)) opts.backgroundColor = [color];
  try {
    return 'data:image/svg+xml;charset=utf-8,' + encodeURIComponent(createAvatar(source, opts).toString());
  } catch (err) {
    return '';
  }
}
