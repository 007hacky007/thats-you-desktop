"""032-language-menu-extra-languages: offer every enabled language on the language screen.

The screen lists only the release's own languages, one picture each. Languages added with extra voices
(see pipeline/voices.py) are in LanguageInfo.txt; they are added after the first entry, as text.
"""
from pipeline.game_edits import *  # noqa: F401,F403

HELPERS = r'''
	private void PortAddLocales()
	{
		string path = Application.streamingAssetsPath + "/Localisation/LanguageInfo.txt";
		if (!System.IO.File.Exists(path))
		{
			return;
		}
		int at = 1;
		foreach (string item in System.IO.File.ReadAllText(path).Split(','))
		{
			int code;
			if (!int.TryParse(item.Trim(), out code) || PortLanguageName(code) == null || m_selectableLocales.LocaleData.Exists(l => (int)l.LocaleCode == code))
			{
				continue;
			}
			LocaleData localeData = new LocaleData();
			localeData.LocaleCode = (Localisation.LocaleCode)code;
			m_selectableLocales.LocaleData.Insert(at++, localeData);
		}
	}

	private static string PortLanguageName(int code)
	{
		switch (code)
		{
		case 3: return "Fran\u00e7ais";
		case 4: return "Italiano";
		case 5: return "Deutsch";
		case 6: return "Espa\u00f1ol";
		case 7: return "Portugu\u00eas";
		case 8: return "Polski";
		case 9: return "\u0420\u0443\u0441\u0441\u043a\u0438\u0439";
		case 12: return "Dansk";
		case 13: return "Suomi";
		case 14: return "Norsk";
		case 15: return "Svenska";
		case 16: return "Nederlands";
		case 17: return "T\u00fcrk\u00e7e";
		case 21: return "\u0395\u03bb\u03bb\u03b7\u03bd\u03b9\u03ba\u03ac";
		case 23: return "\u010ce\u0161tina";
		case 24: return "Magyar";
		default: return null;
		}
	}

	private static void PortLabel(SelectableLocaleData data)
	{
		data.LocaleImage.enabled = false;
		GameObject label = new GameObject("PortLanguageName", typeof(RectTransform));
		RectTransform rect = (RectTransform)label.transform;
		rect.SetParent(data.LocaleImage.transform, false);
		rect.sizeDelta = new Vector2(600f, 90f);
		UnityEngine.UI.Text text = label.AddComponent<UnityEngine.UI.Text>();
		text.font = Resources.GetBuiltinResource<Font>("LegacyRuntime.ttf");
		text.fontSize = 40;
		text.fontStyle = FontStyle.Bold;
		text.alignment = TextAnchor.MiddleCenter;
		text.text = PortLanguageName((int)data.LocaleCode);
	}
'''

STEPS = [
    File("Assets/Scripts/Assembly-CSharp/ScrollToLanguage.cs", [
        InMember("ScrollToLanguage.Awake", [
            (r"m_languages = new ", "PortAddLocales();\n\t\tm_languages = new ", 1),
            (r"\.SetNativeSize\(\);", ".SetNativeSize();\n\t\t\tif (localeData.LocaleImage == null)\n"
                                      "\t\t\t{\n\t\t\t\tPortLabel(selectableLocaleData);\n\t\t\t}", 1),
        ]),
        AddMembers("ScrollToLanguage", HELPERS),
    ]),
]

RECIPE = Recipe("032-language-menu-extra-languages", STEPS)
