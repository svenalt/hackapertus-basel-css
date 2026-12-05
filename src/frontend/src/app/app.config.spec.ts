import { transitionKind } from './app.config';

describe('transitionKind', () => {
  it('opens the assistant as a circle from the help sheet', () => {
    expect(transitionKind('', 'assistent', true)).toBe('ka-vt-open');
  });

  it('closes it back into the sheet on the welcome screen', () => {
    expect(transitionKind('assistent', '', true)).toBe('ka-vt-close');
  });

  it('fades between the other pages', () => {
    expect(transitionKind('', 'login', false)).toBe('ka-vt-fade');
    expect(transitionKind('login', 'konto', false)).toBe('ka-vt-fade');
    expect(transitionKind('konto', 'dokumente', false)).toBe('ka-vt-fade');
  });

  it('fades for a chat opened from the account, and back to it', () => {
    expect(transitionKind('konto', 'assistent', false)).toBe('ka-vt-fade');
    expect(transitionKind('assistent', 'konto', false)).toBe('ka-vt-fade');
  });

  it('fades when the assistant opened from the sheet goes elsewhere than the welcome screen', () => {
    expect(transitionKind('assistent', 'konto', true)).toBe('ka-vt-fade');
  });
});
