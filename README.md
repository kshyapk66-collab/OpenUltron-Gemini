# OpenUltron-Gemini

Windows EXE launcher for [OpenUltron](https://github.com/codeWithNitish01/OpenUltron) with a Gemini API brain (local `qwen3.5:2b` fallback). Download `OpenUltron-Gemini.exe` from Releases.

```text
OpenUltron - Gemini API EXE
============================
Original project: codeWithNitish01/OpenUltron (Apache-2.0), Stanford
OpenJarvis par bana hai. Wake word "Ultron" hi rahega, koi rebrand nahi.
Ye launcher usi ko Gemini API brain ke saath chalata hai.

EXE KAISE CHALANA HAI
---------------------
1. OpenUltron-Gemini.exe par double-click karo. Ek desktop window khulegi
   (browser nahi).
2. Pehli baar Gemini API key maangega. Apni key wahi dalo - key sirf tumhare
   PC par save hogi: C:\Users\<tum>\.openjarvis\cloud-keys.env
   KEY CHAT ME KABHI MAT BHEJNA. Key screen par dobara nahi dikhegi.
   Key na ho to "Bina key local mode" bhi chal sakta hai (jawab local
   model dega, thoda slow/smart kam hoga).
3. "Start Ultron" dabao.

PEHLE RUN ME KYA DOWNLOAD HOGA (time lagega, window band mat karna)
-------------------------------------------------------------------
- Jo tools pehle se nahi hain: Git, Python 3.12, Node.js, Ollama, uv
  (winget se auto-install)
- OpenUltron repo: C:\Users\<tum>\OpenUltron
- Python + frontend packages
- Local fallback model qwen3.5:2b, lagbhag 2 GB (Gemini fail ho to ye
  jawab dega; GTX 1660 Super 6GB par aaram se chalega)
Total pehla run aam taur par 10-30 minute, internet speed par depend.
Dusri baar exe seedha Ultron launch karega, install skip ho jayega.

TEST COMMANDS (orb/HUD khulne ke baad bolo)
------------------------------------------
- Ultron, tum kaun ho?
- Ultron, time kya hai?
- Ultron, Chrome kholo
- Ultron, meri screen par kya hai?

KEY BADLNA / MODEL BADLNA
-------------------------
- Window me "Key badlo" button hai.
- Model default gemini-2.5-flash hai. Badalna ho to cloud-keys.env me
  GEMINI_MODEL=... wali line badal do.

ERROR AAYE TO
-------------
- Error wali window ka screenshot bhej do.
- Log file: C:\Users\<tum>\.openjarvis\openultron-gemini-launcher.log
- "Update / Repair" button pura install dobara check kar deta hai.
```
