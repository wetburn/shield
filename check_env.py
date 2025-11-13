import os
from dotenv import load_dotenv
load_dotenv()

print("DXS_DEBUG =", os.getenv("DXS_DEBUG"))
print("REQUIRE_PAID_SOCIALS =", os.getenv("REQUIRE_PAID_SOCIALS"))
