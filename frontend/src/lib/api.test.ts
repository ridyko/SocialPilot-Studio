import { describe, it, expect } from 'vitest';
import { formatBytes, formatDuration } from './api';

describe('frontend utilities', () => {
  it('formats file sizes cleanly', () => {
    expect(formatBytes(0)).toBe('0 B');
    expect(formatBytes(1024)).toBe('1.0 KB');
    expect(formatBytes(1024 * 1024 * 5)).toBe('5.0 MB');
  });

  it('formats video durations cleanly', () => {
    expect(formatDuration(null)).toBe('—');
    expect(formatDuration(65)).toBe('1:05');
    expect(formatDuration(120)).toBe('2:00');
  });
});
