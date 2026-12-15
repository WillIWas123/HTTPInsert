from setuptools import setup, find_packages

with open("README.md", "r", encoding="utf-8") as f:
    LONG_DESCRIPTION = f.read()

VERSION = "4.0.0"
DESCRIPTION = "HTTPInsert - find insertion points in HTTP requests and inject payloads into any part"

setup(
    name="httpinsert",
    version=VERSION,
    author="William Kristoffersen",
    author_email="william.kristof@gmail.com",
    description=DESCRIPTION,
    long_description=LONG_DESCRIPTION,
    long_description_content_type="text/markdown",
    packages=find_packages(exclude=["tests", "tests.*"]),
    install_requires=["requests>=2.31,<3", "urllib3>=2,<3", "lxml"],
    extras_require={"test": ["pytest"]},
    python_requires=">=3.9",
    keywords=["python", "httpinsert", "security", "fuzzing", "pentest"],
    classifiers=[
        "Programming Language :: Python :: 3",
        "License :: OSI Approved :: MIT License",
    ],
    license="MIT",
)
