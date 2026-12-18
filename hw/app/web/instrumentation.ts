export async function register() {
  if (process.env.NEXT_RUNTIME === 'nodejs') {
    const { ensureDispatcherStarted } = await import('./lib/dispatcher');
    ensureDispatcherStarted();
  }
}
