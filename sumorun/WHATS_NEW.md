# What's new in SumoServe

The section of a version is the first part of its release notes (`sumorun/scripts/release_files.py`).

## 0.1.18

- **Stop, next to Unload.** It ends a load, an answer or a stuck model, and every question that waits, then frees the card and the memory in a few seconds. SumoServe stays open, and your next question loads the model again.
- **The model list shows which model is loaded**, and its family titles look like titles.
- **Fixed: Windows logged an engine crash each time SumoServe started with Qwen4.** It was a short check at the start, never the loaded model.
- **Beta: AMD Radeon cards.** SumoServe now runs on the Radeon RX 6000, 7000 and 9000 cards with 8 GB or more, on Windows and Linux, with an engine made for them. The Windows setup brings the right engine; on Linux add it with `sudo apt install sumoserve-radeon`. Qwen4 models only for now. Not tried on a real AMD card by us yet.
- **Mac: UD-IQ3_XXS and UD-Q4_K_XL are now tested on a Mac mini M4 with 16 GB of memory.** UD-Q4_K_XL writes about 9 tokens a second there.

## 0.1.16

- **Beta: Intel Arc B-series cards.** SumoServe now runs on the Arc B580, B570, B50, B60, B65 and B70, on Windows and Linux, with an engine made for them. The setup finds the card and brings the right engine. Qwen4 models only for now. Not tried on a real Intel card by us yet.
- **The Windows setup lists only what a PC can run.** It also showed a model for Macs and two older builds.
- **Mac: the model list compares each build with the Mac's own default, UD-Q2_K_XL.** UD-Q5_K_XL is now tested on a Mac mini M4 with 16 GB of memory: about 8 tokens a second.

## 0.1.15

- **Mac: Qwen3.8-Flash-Next runs.** It did not start on a Mac before. On a Mac mini M4 with 16 GB of memory, the 125B model reads its experts from the SSD and writes 6 tokens a second.
- **Beta: Tesla V100.** Next to a smaller RTX or GTX 16 card, SumoServe now runs on the V100, with the engine made for it. It used to start on the other card. Not tried on a real V100 yet.
- **The setup names the driver an older card needs.** NVIDIA's drivers after 580 leave out the V100 and the GTX 10 series. The setup page now says so and says which driver to install.

## 0.1.14

- **Mac: a new install starts with UD-Q2_K_XL.** On a Mac mini M4 with 16 GB of memory it writes 19 tokens a second, where UD-IQ4_XS writes 15.5, and the download is 28.6 GB instead of 32.9. A Mac that is already set up keeps its model; the other one is in Advanced settings > Model.
- **Mac: an uncensored build that runs there.** SC117's abliterated UD-Q2_K_XL is in Advanced settings > Model. With UD-Q2_K_XL already on the Mac it downloads 16.2 GB: they share their other files.
- **Mac: the model list shows only the builds that run there.** It also listed four builds in number formats the Mac's engine does not read yet.

## 0.1.13

- **Two new Qwen4 builds from Unsloth (Dynamic v3.5): UD-IQ3_S and UD-Q2_K_XL.** Both need less memory than UD-IQ4_XS, which stays the default. Find them in Advanced settings > Models.
- **UD-IQ3_XXS and UD-Q4_K_XL have a newer version.** If you use one of them, the list shows the new one with an Update button. The one you have keeps working until you change it.
- With one of these already on your PC, another one downloads 16 to 25 GB instead of 29 to 37: they share their second file.
- **Qwen4 needs much less RAM on a 24 GB card.** RAM now holds only the parts of the model that do not fit on the card. On an RTX 3090 Ti, UD-IQ4_XS keeps about 3 GB of the model in RAM instead of 17, at the same speed.
- **Faster on PCs with 32 GB of RAM or less.** SumoServe now keeps 4 GB of RAM free there instead of 8, so more of the model stays in RAM. On a GTX 1070 Ti with 32 GB of RAM, UD-IQ4_XS writes 50 tokens a second instead of 35. Your own number in "RAM kept free" stays.

## 0.1.12

- **Beta: SumoServe for the Mac.** For Macs with an Apple chip, 16 GB of memory or more and macOS 15 or newer. It runs Qwen4 and Qwen3.8-Flash-Next: chat, code, tools and pictures. It updates itself.
- **The Benchmark tab says that the model is loading**, and keeps the reason on the page when a run fails.

## 0.1.11

- **Fixed: one click, one tab.** Clicking the SumoServe icon several times while it started opened a tab for each click. Now one page opens, however often you click, and a click while it is open brings that tab to the front.
- **Fixed: the page opens at once.** It says that SumoServe is starting, then becomes the page.
- **Fixed: the page opens in Sumo** when Sumo is installed.
- **Fixed: Skip works while a model downloads.** It ends the download and starts SumoServe without a model. What was downloaded is kept for later.
- **Fixed: the installer shows Skip** on its model page. Before, it was the last entry of the model list.

## 0.1.9

- **SumoServe for Linux.** Ubuntu 22.04, Debian 12 or newer. It installs and updates through apt, and also runs on a server without a desktop, as a service.
- **Beta: Qwen4 for RTX 50 cards.** The NVFP4 build uses the 4-bit format their AI cores read directly. On an RTX 50 card, find it in the model list, marked Beta.
- **DFlash 2 for Qwen4.** A second way to write faster: ahead of MTP for code and JSON, slightly behind it for chat. Choose it in Advanced settings > Drafting. It downloads once (0.79 GB) and needs an RTX card. MTP stays the default.
- **A clearer model list.** Each model family has its own title, and an i beside a model tells you what to know before you pick it.
- **Remove asks first, by name.** Its question names the model and starts on Cancel.

## 0.1.6

- **Fixed:** Muse Glimmer and NemoChonk take pictures and long prompts from the first message. Before, a page opened while the model was still loading said pictures were off until you reloaded it.

## 0.1.5

- **New model: Muse Glimmer 1.5 30B, from Meta.** Chat, code, tools and pictures, all on your own computer. Pick it in the model list.
- **Two sizes.** The larger one is for graphics cards with 16 GB or more. The smaller one runs on cards from 8 GB; there it shares the work with your processor and writes slower.
- **Fixed:** the Benchmark tab counts the picture right with models that always think first.

## 0.1.4

- **Remove any model, the one in use too.** SumoServe goes on with another model on your computer, or with none until you pick one.
- **Qwen4 writes faster.** The Draft layer setting now works with every Qwen4 version, and the Monitor page says so when your card has no room for it.
- **Fixed:** a setting is saved even when another program has the settings file open at that moment.

## 0.1.3

- **SumoServe for Linux.** Unpack the archive and start SumoServe. It works with NVIDIA cards from the GTX 10 series on.

## 0.1.2

- **Choose any model from the start.** The installer and the first start list every model, not one.
- **Any drive.** Pick the folder in the installer, and SumoServe downloads the model there and sets it up by itself the first time it opens.
- **Skip the model for now.** SumoServe opens without one. Download a model, or connect files you already have, in settings.
- **Fixed:** a full drive no longer reads as a PC that cannot run SumoServe. Choose another folder and go on.

## 0.1.1

- **Updates inside SumoServe.** A new version shows at the top of the page: click Download, then Restart to update. Your chats, settings and models stay.
- **New models appear in the list by themselves.** NemoChonk-Nano-95B-A7B is the first new one.
- **SumoServe now checks for updates** when it starts and about once an hour. A new version waits for your click; a newer engine or a small update downloads by itself. To turn it all off, use Advanced settings > App > Check for updates. Then Check now in the About tab updates by hand. The [Privacy Policy](https://amplifiedarchitect.com/sumo/privacy/#sumoserve) says what is sent.
- **Coming from 0.1.0?** Install this version once by hand, over the old one.
