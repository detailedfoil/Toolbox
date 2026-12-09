Trade Counter Test Terminal

1. Extract the ZIP and open TradeCounter-Test-Terminal.exe on Windows x64.
2. In ClearTerm, refresh the window list, select Trade Counter Test Terminal,
   then choose Use window. Click the terminal if it needs focus.
3. Press Enter to advance one screen. It loops after screen 32.
   Backspace goes to the previous screen. Home returns to screen 1.
   Use ClearTerm's Ctrl+Alt+F8 shortcut to flip between the two views.

All screens use fictional data. The terminal stays in the same window
throughout. The contents of menus and pop-ups are examples. Enter always
advances the screen.

Screen   What to look for
1        Basic menu. Can ClearTerm make the headings easy to read?
2        Stock enquiry. Do the descriptions, codes and prices stay aligned?
3        Sales order. Compare zeroes, negative values, unit prices and VAT.
4        Single pop-up. Does ClearTerm read the text inside the border?
5        Nested confirmation. Check the second border and its foreground text.
6        Dense stock ledger. Compare IV-0O01 and IV-O001 and check the fractions,
         quantities and decimal prices. Look for clipped or merged columns.
7        Coloured warnings. Check that the yellow and red rows remain legible.
8        Dim, small type, mixed glyphs and a double-bordered error dialog.
         Look for readable fallback when OCR is unsure.
9-32     24 made-up pages, all different: menus, forms, tables, reports and
         pop-ups; green, amber, white, cyan, blue and grey-green screens;
         80 and 132 columns; reverse-video bars and rows; and key hints along
         the bottom in every style (F3=EXIT, F1:HELP, <F4> PROMPT, [ESC],
         PF11 DELETE). They use Consolas, Lucida Console and Courier New in
         turn, smoothed the way this PC smooths text (ClearType on most).
         They come from ClearTerm's own stress test (clearterm/stress.py,
         copied into pages.h by tools/make_terminal_pages.py).

The executable is standalone and requires no installation, accounts or
network connection. ClearTerm is opened separately.

Source is included. The executable was cross-built on Linux for Windows x64.
The paint layout and key handling passed Linux tests with stubbed Win32
calls. The executable and its overlay pairing still need a Windows run.

Rebuild from source using build-windows.cmd in a 64-bit MinGW-w64 shell,
or run python3 crossbuild.py TradeCounter-Test-Terminal.exe on x86-64 Linux
with GCC, LLVM 19 and GNU ld with i386pep support.
