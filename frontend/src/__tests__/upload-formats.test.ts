import { describe, expect, it } from "vitest";
import { isAboutTheFile, isAcceptedUploadName } from "@/lib/upload-formats";

describe("upload-formats", () => {
  it("accepts the listed extensions in any case, and nothing else", () => {
    for (const name of ["a.csv", "B.XLSX", "c.xls", "d.pdf", "e.xml"]) expect(isAcceptedUploadName(name)).toBe(true);
    for (const name of ["notlar.txt", "csv", "a.csv.exe", "a.docx"]) expect(isAcceptedUploadName(name)).toBe(false);
  });

  it("a used-up quota (402) or an unreadable meter (503) is not about the file", () => {
    expect(isAboutTheFile({ status: 402 })).toBe(false);
    expect(isAboutTheFile({ status: 503 })).toBe(false);
    expect(isAboutTheFile({ status: 400 })).toBe(true);
    expect(isAboutTheFile({ status: 413 })).toBe(true);
    expect(isAboutTheFile(new Error("x"))).toBe(true);
    expect(isAboutTheFile(null)).toBe(true);
  });
});
