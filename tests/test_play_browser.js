/* Browser integration test. Requires the Academy Python environment and Playwright. */
const assert = require('node:assert/strict');
const {spawn} = require('node:child_process');
const {createInterface} = require('node:readline');
const path = require('node:path');
const {chromium} = require('playwright');

async function checkSeatLayout(page) {
  const [far, board, near, scene] = await Promise.all(
    ['#bot-cards', '#board', '#hero-cards', '#table-scene'].map(selector => page.locator(selector).boundingBox())
  );
  assert.ok(far.y + far.height <= board.y, 'Opponent cards must be above the shared board');
  assert.ok(near.y >= board.y + board.height, 'Your cards must be below the shared board');
  for (const box of [far, board, near]) {
    assert.ok(box.x >= scene.x && box.x + box.width <= scene.x + scene.width);
  }
  const panel = await page.locator('.table-panel').boundingBox();
  for (const plate of await page.locator('.nameplate').all()) {
    const box = await plate.boundingBox();
    assert.ok(box.x >= panel.x && box.x + box.width <= panel.x + panel.width, 'Seat labels must fit the visible table');
  }
}

async function main() {
  const server = spawn(process.env.POKERAI_PYTHON || 'python', ['-u', '-c', [
    'from pokerai.web.server import AnalysisService, ThreadingHTTPServer, make_handler, threading',
    'server = ThreadingHTTPServer(("127.0.0.1", 0), make_handler(AnalysisService(), threading.Lock()))',
    'print(server.server_port, flush=True)',
    'server.serve_forever()'
  ].join('\n')], {cwd: path.resolve(__dirname, '..'), stdio: ['ignore', 'pipe', 'inherit']});
  let browser;
  try {
    const port = await new Promise((resolve, reject) => {
      server.once('error', reject);
      server.once('exit', code => reject(Error('Test server exited: ' + code)));
      createInterface({input: server.stdout}).once('line', resolve);
    });
    assert.match(port, /^\d+$/);
    const url = 'http://127.0.0.1:' + port;
    browser = await chromium.launch({channel: process.env.POKERAI_BROWSER || 'chromium'});
    for (const width of [1280, 768, 390, 320]) {
      const page = await browser.newPage({viewport: {width, height: 900}});
      const errors = [];
      page.on('pageerror', error => errors.push(error.message));
      await page.goto(url);
      await page.getByRole('link', {name: 'Player console'}).click();
      await page.locator('#opponent').selectOption('calling_station');
      await page.getByRole('button', {name: 'Deal hand', exact: true}).click();
      const fold = page.getByRole('button', {name: 'Fold', exact: true});
      await fold.waitFor();
      assert.equal(await page.locator('#review').isVisible(), false);
      assert.equal(await page.locator('#bot-cards .back').count(), 2);
      await checkSeatLayout(page);
      assert.equal(await page.locator('#hero-dealer').isVisible(), true);
      assert.equal(await page.locator('#bot-dealer').isVisible(), false);
      assert.equal(await page.locator('#hero-wager').innerText(), '0.5 BB');
      assert.equal(await page.locator('#bot-wager').innerText(), '1 BB');
      assert.equal(await page.locator('#pot').innerText(), '1.5 BB');
      assert.equal((await page.request.get(url + '/heads-up-room.jpg')).headers()['content-type'], 'image/jpeg');
      const hole = await page.locator('#hero-cards').innerText();
      await page.reload();
      await fold.waitFor();
      assert.equal(await page.locator('#hero-cards').innerText(), hole);
      assert.equal(await page.locator('#opponent').inputValue(), 'calling_station');
      assert.equal(await page.locator('#opponent').isDisabled(), true);
      assert.equal(await page.evaluate(() => document.documentElement.scrollWidth <= innerWidth), true);
      if (process.env.POKERAI_SCREENSHOTS) {
        await page.screenshot({path: path.join(process.env.POKERAI_SCREENSHOTS, 'table-' + width + '.png'), fullPage: true});
      }
      await fold.click();
      await page.locator('#decisions li').first().waitFor();
      assert.match(await page.locator('#status').innerText(), /folded.*lost 0\.5 BB/i);
      assert.equal(await page.locator('#bot-cards .back').count(), 2);
      assert.match(await page.locator('#decisions').innerText(), /Preflop[\s\S]*Fold[\s\S]*Recommended/);
      assert.equal(await page.locator('#hero-wager').isVisible(), false);
      assert.equal(await page.locator('#bot-seat.won').count(), 1);
      // Limp and check/call from the button. The bot never faces a bet so this
      // must reach showdown, regardless of its cards or random action choices.
      await page.locator('#position').selectOption('button');
      await page.getByRole('button', {name: 'Deal next hand'}).click();
      const passive = page.getByRole('button', {name: /^(Check|Call [\d.]+ BB)$/});
      await passive.waitFor();
      await page.evaluate(() => {
        const seat = document.getElementById('bot-seat');
        let start;
        new MutationObserver((_, observer) => {
          if (seat.classList.contains('to-act')) {
            start ??= performance.now();
            document.documentElement.dataset.botControls = document.querySelectorAll('#actions button:enabled').length;
          } else if (start !== undefined) {
            document.documentElement.dataset.botPause = performance.now() - start;
            observer.disconnect();
          }
        }).observe(seat, {attributeFilter: ['class']});
      });
      let decisions = 0;
      while (true) {
        const [response] = await Promise.all([
          page.waitForResponse(r => r.url().endsWith('/api/play/act')),
          passive.click()
        ]);
        const hand = await response.json();
        assert.equal(response.status(), 200);
        assert.equal(hand.revision, ++decisions);
        if (decisions === 1) {
          await page.waitForFunction(() => document.documentElement.dataset.botPause);
          const {botPause, botControls} = await page.locator('html').evaluate(el => ({...el.dataset}));
          assert.equal(botControls, '0');
          assert.ok(Number(botPause) >= 480 * hand.opponent_turns.length, 'Pause for each opponent turn');
        }
        if (hand.result) {
          assert.equal(hand.result.ending, 'showdown');
          assert.equal(hand.board.length, 5);
          assert.equal(hand.stacks_bb[0] + hand.stacks_bb[1], 200);
          break;
        }
        await page.waitForFunction(rev => document.querySelectorAll('#history li').length === rev, hand.history.length);
        await checkSeatLayout(page);
        if (process.env.POKERAI_SCREENSHOTS && hand.street === 'flop') {
          await page.screenshot({path: path.join(process.env.POKERAI_SCREENSHOTS, 'flop-' + width + '.png'), fullPage: true});
        }
        assert.equal(await page.locator('#review').isVisible(), false);
      }
      await page.locator('#decisions li').first().waitFor();
      assert.equal(await page.locator('#decisions li').count(), decisions);
      assert.equal(await page.locator('#bot-cards .back').count(), 0);
      await checkSeatLayout(page);
      assert.match(await page.locator('#status').innerText(), /^Showdown/);
      await page.getByRole('button', {name: 'Deal next hand'}).click();
      const size = page.getByLabel('Custom raise to (BB)', {exact: true});
      await size.fill('1.99');
      await page.getByRole('button', {name: 'Raise', exact: true}).click();
      assert.equal(await size.evaluate(input => input.validity.rangeUnderflow), true);
      await size.fill('2.25');
      let [response] = await Promise.all([
        page.waitForResponse(r => r.url().endsWith('/api/play/act')), size.press('Enter')
      ]);
      let customHand = await response.json();
      assert.equal(response.status(), 200);
      assert.equal(customHand.history[0].action, 'Raise to 2.25 BB');
      while (!customHand.result) {
        await page.waitForFunction(count => document.querySelectorAll('#history li').length === count, customHand.history.length);
        [response] = await Promise.all([
          page.waitForResponse(r => r.url().endsWith('/api/play/act')), passive.click()
        ]);
        assert.equal(response.status(), 200);
        customHand = await response.json();
      }
      await page.locator('#decisions li').first().waitFor();
      assert.match(await page.locator('#decisions li').first().innerText(), /Raise to 2\.25 BB[\s\S]*Custom size outside/);
      assert.equal(await page.locator('#custom-sizing').isVisible(), false);
      await page.locator('#position').selectOption('alternate');
      await page.locator('#opponent').selectOption('balanced');
      await page.getByRole('button', {name: 'Deal next hand'}).click();
      await page.waitForFunction(() => document.getElementById('hero-name').textContent === 'You · BB');
      assert.equal(await page.locator('#bot-dealer').isVisible(), true);
      assert.equal(await page.locator('#hero-dealer').isVisible(), false);
      assert.match(await page.locator('#bot-name').innerText(), /Balanced/);
      assert.deepEqual(errors, []);
      await page.close();
    }
    console.log('Player console passed at desktop and phone widths.');
  } finally {
    if (browser) await browser.close();
    server.kill();
  }
}

main().catch(error => { console.error(error); process.exitCode = 1; });
