import os

from dotenv import load_dotenv
from openai import OpenAI
from tavily import TavilyClient

# Define config constants
MODEL_NAME = "gpt-4o"
TEMPERATURE = 0.7
MAX_TOKENS = 500

CLUB_INFO = (
    "We are DSCubed, a student-run club at the University of Melbourne focused on connecting students with real-world tech innovation. "
    "Our mission is to empower the next generation of data scientists, and software engineers through industry events, mentorship programs, and hands-on projects."
)

# Load environment variables
load_dotenv()
client = OpenAI(api_key=os.getenv("OPENAI_API_KEY"))
tavily_client = TavilyClient(api_key=os.getenv("TAVILY_API_KEY"))

# Helper function to generate completion using OpenAI
def generate_completion(prompt: str, system_role: str) -> str:
    response = client.chat.completions.create(
        model=MODEL_NAME,
        messages=[
            {"role": "system", "content": system_role},
            {"role": "user", "content": prompt}
        ],
        temperature=TEMPERATURE,
        max_tokens=MAX_TOKENS
    )
    return (response.choices[0].message.content or "").strip()

# Function to generate personalised message using scraped website content
def generate_personalised_with_website(company: str, website_content: str) -> str:
    prompt = (
        f"Using the company name '{company}' and the following extracted website content:\n\n{website_content}\n\n"
        f"Here is some information about our club:\n{CLUB_INFO}\n\n"
        "Write exactly two sentences for a sponsorship reach-out email section that is specific and relevant to the company. "
        "Keep the tone professional and engaging, suitable for an initial outreach. Do not exceed two sentences."
    )
    return generate_completion(prompt, "You are a professional industry outreach person at a student club.")

# Function to generate personalised message using provided company info string
def generate_personalised_with_string(company: str, company_info: str) -> str:
    prompt = (
        f"Using the company name '{company}' and the following company info:\n{company_info}\n\n"
        f"Here is our student club info:\n{CLUB_INFO}\n\n"
        "Write exactly two sentences for a sponsorship reach-out email section that is specific and relevant to the company. "
        "Use a professional and engaging tone. Do not exceed two sentences."
    )
    return generate_completion(prompt, "You are a professional and kind recruiter at a student club.")

# Function to scrape website text (limited to first 300 words)
def scrape_website_text(url: str, limit_words: int = 300) -> str:
    response = tavily_client.extract(
        url,
        include_images=False,
        include_favicon=False,
        extract_depth="advanced",
        format="Text"
    )
    full_text = " ".join(r["raw_content"] for r in response["results"])
    return " ".join(full_text.split()[:limit_words])

# Function to handle regeneration prompt
def prompt_regeneration(generate_fn) -> None:
    while True:
        output = generate_fn()
        print("\nGenerated message:")
        print(output)
        choice = input("\nPress [r] to regenerate, [q] to quit, or any other key to accept: ").strip().lower()
        if choice == "r":
            continue
        if choice == "q":
            break
        print("\nMessage accepted.")
        break


# Main function to run the personalised message generation
def run_personalised_message(company: str, website_link: str, company_info: str):
    """Main interactive entry point."""
    print("Choose input method:")
    print("[1] Use company info string")
    print("[2] Scrape from website")
    choice = input("Enter your choice (1 or 2): ").strip()

    if choice == "1":
        prompt_regeneration(lambda: generate_personalised_with_string(company, company_info))
        return

    if choice == "2":
        content = scrape_website_text(website_link)
        prompt_regeneration(lambda: generate_personalised_with_website(company, content))
        return

    print("Invalid choice. Please enter 1 or 2.")

# Example usage
if __name__ == "__main__":
    # Example usage
    company_name = "Ed STEM"
    website_link = "https://edstem.org/about"
    company_info_string = (
        "We recently collaborated with In-Logic, a leading provider of IT solutions and services. We would love to explore potential sponsorship opportunities with them."
    )

    run_personalised_message(company_name, website_link, company_info_string)