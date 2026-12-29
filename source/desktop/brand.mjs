// يضع اسم Jarvis وأيقونته في الملف التنفيذي.  RESEDIT_DIR=<مجلد فيه resedit> node brand.mjs Jarvis.exe icon.ico
import fs from 'node:fs';
import { createRequire } from 'node:module';

const ResEdit = await import(createRequire(`${process.env.RESEDIT_DIR || process.cwd()}/x.js`).resolve('resedit'));
const [, , exeFile, icoFile] = process.argv;
const exe = ResEdit.NtExecutable.from(fs.readFileSync(exeFile), { ignoreCert: true });
const res = ResEdit.NtExecutableResource.from(exe);
const ico = ResEdit.Data.IconFile.from(fs.readFileSync(icoFile));
const group = ResEdit.Resource.IconGroupEntry.fromEntries(res.entries)[0];
ResEdit.Resource.IconGroupEntry.replaceIconsForResource(res.entries, group.id, group.lang, ico.icons.map((i) => i.data));
const v = ResEdit.Resource.VersionInfo.fromEntries(res.entries)[0], lang = v.getAllLanguagesForStringValues()[0];
v.setStringValues(lang, { ProductName: 'Jarvis', FileDescription: 'Jarvis', InternalName: 'Jarvis', OriginalFilename: 'Jarvis.exe', CompanyName: '', LegalCopyright: '' });
v.setFileVersion(1, 0, 0, 0); v.setProductVersion(1, 0, 0, 0);
v.outputToResourceEntries(res.entries);
res.outputResource(exe);
fs.writeFileSync(exeFile, Buffer.from(exe.generate()));
