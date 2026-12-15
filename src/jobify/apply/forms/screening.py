"""High-confidence screening labels. A known label with no value must not fall through to a broader rule."""
import re

from .fields import Fill

# Exact aliases avoid turning an employer-specific question into a reusable fact.
ALIASES = {
    "preferred_location": ("preferred location", "preferred work location", "what is your preferred location"),
    "currently_employed": ("are you currently employed", "currently employed", "are you currently working"),
    "rotational_shifts": ("are you ready to work in 247 rotational shift timings",
                          "are you willing to work 247 rotational shifts", "available for 247 rotating shifts"),
    "job_change_reason": ("reason for job change", "reason for changing jobs", "what is the reason for job change",
                          "why are you looking for a change", "why are you changing jobs"),
    "ai_tools": ("what ai tools do you use daily", "which ai coding tools do you use daily",
                 "what ai tools do you use in your daily work how frequently", "what ai tools do you use in your daily work"),
    "current_annual_salary": ("current annual salary", "current yearly salary"),
    "expected_annual_salary": ("expected annual salary", "expected yearly salary", "desired annual salary"),
    "postal_code": ("zip", "zip code", "postal code", "zipcode", "pincode", "pin code", "zip codepostal code",
                    "zip postal code", "postalzip code", "postal code zip code", "current postal code", "zip code postal code"),
    "address": ("address", "mailing address", "street address", "address line 1", "current address", "full address"),
    "region": ("state", "province", "stateprovince", "state province", "state or province", "region"),
    "school": ("school", "college", "university", "institution", "name of the college", "collegeuniversity",
               "school name", "university name", "school or university"),
    "discipline": ("discipline", "field of study", "major", "specialization", "degree discipline"),
    "education_start": ("education start year", "year of admission", "degree start year"),
    "graduation_year": ("graduation year", "year of graduation", "year of passing", "degree end year",
                        "expected graduation year", "education end year"),
    "experience_years": ("years of experience", "total work experience", "total experience", "years of work experience",
                         "total years of experience", "how many years of experience do you have in overall",
                         "how many years of professional experience do you have", "total experience in years",
                         "what is your total work experience", "years of professional experience"),
    "serving_notice": ("are you serving notice", "are you serving notice period", "serving notice period",
                       "are you currently serving your notice period", "are you serving your notice period",
                       "are you currently serving notice period", "if you are currently employed are you serving your notice period"),
    "resigned": ("have you resigned", "have you resigned from your current employer"),
    "last_working_date": ("last working date", "last working day", "what is your last working date",
                          "what is your last working day", "date of last working day"),
    "hybrid": ("are you open to hybrid work", "are you willing to work hybrid", "are you open to a hybrid work model",
               "are you comfortable working in a hybrid model", "are you willing to work in a hybrid environment"),
    "onsite": ("are you willing to work onsite", "are you comfortable working onsite", "are you open to onsite work",
               "are you willing to work from the office"),
    "eastern_hours": ("can you work us eastern hours from india", "can you work us eastern hours",
                      "are you available to work us eastern hours", "can you work est hours"),
    "pacific_hours": ("can you work us pacific hours from india", "can you work us pacific hours",
                      "are you available to work us pacific hours", "can you work pst hours"),
    "current_ctc": ("current ctc", "current total compensation", "current total annual compensation",
                    "current annual ctc", "current annual compensation", "current compensation"),
    "expected_ctc": ("expected ctc", "desired ctc", "expected annual ctc", "expected annual compensation",
                     "expected total compensation", "expected total annual compensation"),
    "fixed_ctc": ("current fixed compensation", "current fixed ctc", "current ctc fixed", "current fixed pay"),
    "variable_ctc": ("current variable compensation", "current variable ctc", "current ctc variable", "current variable pay"),
}
INDEX = {alias: key for key, labels in ALIASES.items() for alias in labels}


def _explicit(key, value):
    if isinstance(value, bool):
        value = "Yes" if value else "No"
    if value is None or value == "":
        return Fill(None, "", "missing application profile answer")
    return Fill(str(value), f"profile:{key}")


def _eligibility(label, details):
    # Only accept the complete question and a single explicitly named jurisdiction.
    match = re.fullmatch(r"(?:are you (?:currently )?(?:legally )?(?:authori[sz]ed|eligible|allowed) to work in "
                         r"|(?:do|will) you (?:now or in the future |currently |now )?(?:need|require) (?:visa )?sponsorship "
                         r"(?:to work )?in )(?:the )?(india|us|usa|united states)( in the future)?", label)
    if not match:
        return None
    country = "india" if match[1] == "india" else "us"
    if label.startswith("are "):
        key = country + "_work_auth"
        if details.get(key) is None:
            # Preserve the matching engine's explanation for a rejected cross-country answer.
            return None
    elif country == "us" and "now or" not in label:
        key = "us_future_sponsorship" if match[2] else "us_current_sponsorship"
    else:
        key = country + "_sponsorship"
    return _explicit(key, details.get(key))


PAY = re.compile(r"\b(?:ctc|compensation|pay|salary|wage|wages)\b", re.I)
OTHER_UNITS = re.compile(
    r"[$€£¥₩₽₺₱₦]|/\s*(?:month|mo|hour|hr|week|day)\b|\b(?:usd|eur|gbp|aud|cad|sgd|aed|jpy|chf|cny|hkd|dollars?|pounds?|euros?|"
    r"lpa|lakhs?|lacs?|crores?|thousands?|millions?|monthly|hourly|daily|weekly|"
    r"per\s+(?:month|mo|hour|hr|week|day))\b", re.I)


def incompatible_pay(question):
    return bool(PAY.search(question) and OTHER_UNITS.search(question))


def _money_key(label):
    label = re.sub(r"^(?:what is |please (?:provide|enter) )?(?:your )?", "", label)
    label = re.sub(r" (?:in )?(?:inr|rupees)(?: per annum)?$", "", label)
    return INDEX.get(label)


def screening(label, f, c):
    if label in ("in what country are you located", "which country do you live in", "country of residence"):
        return _explicit("country", c.country)
    if label in ("city", "current city", "city of residence", "in which city are you located", "location city"):
        value = c.location if f.kind == "combobox" else c.details.get("city")
        return _explicit("city", value or c.location)
    if (label in ("notice period", "notice period days", "notice period in days", "what is your notice period")
            and (f.kind == "number" or "days" in label)):
        return _explicit("notice", c.notice_days)
    if ("sponsor" in label or "to work in" in label) and label not in INDEX:
        return _eligibility(label, c.details)
    if "serving" in label and "notice" in label and label not in INDEX:
        return Fill(None, "", "combined notice question needs an exact answer")
    return _profile_field(label, f, c)


def _profile_field(label, f, c):
    if label in ("home location", "what is your current location"):
        return _explicit("location", c.location)
    if label in ("how soon you can join us", "how soon can you join"):
        return _explicit("start_date", c.start_date)
    key = INDEX.get(label)
    if not key and re.search(r"\b(?:ctc|compensation|pay|salary)\b", label):
        key = _money_key(label)
    if key == "ai_tools" and c.details.get(key) and "frequently" in label:
        return _explicit(key, f"Daily: {c.details[key]}")
    return _explicit(key, c.details.get(key)) if key else None
